# frozen_string_literal: true

require 'json'
require 'open3'
require 'timeout'
require_relative 'agent_radio_config'

class AgentRadioDesktop
  def initialize(peekaboo, playwright:, python:)
    @command = [python, File.expand_path('agent_radio_app_server.py', __dir__), peekaboo, playwright]
  end

  def reply(text)
    start unless @process&.alive?
    @input.puts(JSON.generate(text: text))
    line = Timeout.timeout(36) { @output.gets }
    raise IOError, 'Computer Use worker closed.' unless line

    JSON.parse(line).fetch('reply')
  rescue Timeout::Error, IOError, SystemCallError, JSON::ParserError
    stop
    'Agent Radio could not get a Computer Use reply.'
  end

  def stop
    return unless @process

    @input.close
    unless @process.join(4)
      begin
        Process.kill('KILL', -@process.pid)
      rescue Errno::ESRCH
        # The worker already exited.
      end
      @process.join
    end
    @output.close
    @process = nil
  end

  private

  def start
    stop
    environment = AgentRadioConfig::PREFIXES.to_h { |prefix| ["#{prefix}_HA_TOKEN", nil] }
    environment['PYTHONDONTWRITEBYTECODE'] = '1'
    @input, @output, @process = Open3.popen2(environment, *@command, pgroup: true)
  end
end
