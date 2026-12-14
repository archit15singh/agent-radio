# frozen_string_literal: true

require 'json'
require 'open3'
require 'timeout'
require_relative 'agent_radio_config'

module AgentCommand
  module_function

  def run(command, workspace, prompt, timeout:)
    environment = AgentRadioConfig::PREFIXES.to_h { |prefix| ["#{prefix}_HA_TOKEN", nil] }
    Open3.popen2(environment, *command, chdir: workspace,
                 err: File::NULL, pgroup: true) do |input, output, process|
      reader = Thread.new do
        Thread.current.report_on_exception = false
        output.read
      end
      finished = false
      begin
        input.write(prompt)
        input.close
        reply = Timeout.timeout(timeout) do
          status = process.value
          [reader.value, status]
        end
        finished = true
        reply
      rescue Timeout::Error
        raise 'The agent did not finish before the deadline.'
      ensure
        unless finished
          begin
            Process.kill('KILL', -process.pid)
          rescue Errno::ESRCH
            # The agent already exited.
          end
          reader.join(1)
        end
      end
    end
  end
end

# Each client process owns one newly created session.
class CodexConversation
  attr_reader :thread_id

  def initialize(workspace, allow_workspace_writes: false)
    @workspace = workspace
    @allow_workspace_writes = allow_workspace_writes
  end

  def reply(transcript, background: false)
    writable = background && @allow_workspace_writes
    command = [
      'codex', '--sandbox', writable ? 'workspace-write' : 'read-only',
      '--ask-for-approval', 'never',
      'exec', '--ignore-user-config', '--skip-git-repo-check', '--json',
      '--disable', 'plugins', '--disable', 'hooks',
      '-c', 'web_search="disabled"'
    ]
    command.concat(['--disable', 'shell_tool']) unless writable
    command.concat(['resume', @thread_id]) if @thread_id
    prompt = "Reply in plain text in one or two short sentences, suitable for speech.\n\n#{transcript}"
    stdout, result = AgentCommand.run(command + ['-'], @workspace, prompt,
                                      timeout: background ? 300 : 35)
    raise "Codex exited with status #{result.exitstatus || 'unknown'}." unless result.success?

    events = stdout.each_line.map { |line| JSON.parse(line) }
    thread = events.find { |event| event['type'] == 'thread.started' }
    thread_id = thread && thread['thread_id']
    completed = events.any? { |event| event['type'] == 'turn.completed' }
    reply = events.reverse_each.find do |event|
      event['type'] == 'item.completed' && event.dig('item', 'type') == 'agent_message'
    end
    answer = reply&.dig('item', 'text').to_s.strip

    unless thread_id && (!@thread_id || @thread_id == thread_id) && completed && !answer.empty?
      raise 'Codex did not report a completed reply on the expected session.'
    end

    @thread_id = thread_id
    answer
  rescue JSON::ParserError
    raise 'Codex returned invalid JSON events.'
  end
end

class ClaudeConversation
  attr_reader :thread_id

  def initialize(workspace)
    @workspace = workspace
  end

  def reply(transcript, background: false)
    command = [
      'claude', '--print', '--output-format', 'json', '--safe-mode',
      '--tools', '', '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}',
      '--permission-mode', 'plan'
    ]
    command.concat(['--resume', @thread_id]) if @thread_id
    prompt = "Reply in one or two short sentences suitable for speech.\n\n#{transcript}"
    stdout, status = AgentCommand.run(command, @workspace, prompt,
                                      timeout: background ? 300 : 35)
    raise 'Claude Code could not complete the request.' unless status.success?

    result = JSON.parse(stdout)
    thread_id = result['session_id']
    answer = result['result'].to_s.strip
    unless result['subtype'] == 'success' && result['is_error'] == false &&
           thread_id.is_a?(String) && !thread_id.empty? &&
           (!@thread_id || @thread_id == thread_id) && !answer.empty?
      raise 'Claude Code did not complete a reply on the expected session.'
    end

    @thread_id = thread_id
    answer
  rescue JSON::ParserError
    raise 'Claude Code returned invalid JSON.'
  end
end

module AgentRadioConversation
  SPOKEN_NAME = /(?:agent[ -]?radio|bird ?line|donebird)/i

  module_function

  def check?(transcript)
    /\Acheck #{SPOKEN_NAME}\z/i.match?(transcript)
  end

  def reply_to(transcript, conversation)
    if check?(transcript)
      _, _, result = Open3.capture3('/usr/bin/ruby', '-c', File.expand_path('../agent-radio', __dir__))
      return result.success? ? 'Agent Radio syntax check passed.' : 'Agent Radio syntax check failed.'
    end

    conversation ? conversation.reply(transcript) : "I heard: #{transcript}"
  end
end
