# frozen_string_literal: true

require 'fileutils'
require 'minitest/autorun'
require 'tmpdir'
require_relative '../lib/birdline_conversation'

class ClaudeConversationTest < Minitest::Test
  def setup
    @workspace = Dir.mktmpdir
    @previous_path = ENV.fetch('PATH')
    ENV['PATH'] = "#{@workspace}:#{@previous_path}"
    executable = File.join(@workspace, 'claude')
    File.write(executable, <<~'SCRIPT')
      #!/usr/bin/ruby
      require 'json'

      prompt = STDIN.read
      abort 'Unexpected tool flags' unless ARGV.include?('--safe-mode') &&
        ARGV[ARGV.index('--tools') + 1].empty? && ARGV.include?('--strict-mcp-config')
      abort 'Notifier credential leaked to agent' if ENV['BIRDLINE_HA_TOKEN'] || ENV['DONEBIRD_HA_TOKEN']
      if prompt.include?('fail')
        puts JSON.generate(subtype: 'success', is_error: true, result: 'Not logged in')
      elsif prompt.downcase.include?('remember')
        abort 'Unexpected resume' if ARGV.include?('--resume')
        puts JSON.generate(subtype: 'success', is_error: false, session_id: 'mock-session', result: 'Remembered.')
      else
        abort 'Wrong resumed session' unless ARGV[ARGV.index('--resume') + 1] == 'mock-session'
        session = prompt.include?('changed') ? 'different-session' : 'mock-session'
        puts JSON.generate(subtype: 'success', is_error: false, session_id: session, result: 'Silver Maple.')
      end
    SCRIPT
    File.chmod(0o700, executable)
    @conversation = ClaudeConversation.new(@workspace)
  end

  def teardown
    ENV['PATH'] = @previous_path
    FileUtils.remove_entry(@workspace)
  end

  def test_resumes_the_exact_session
    saved_token = ENV['BIRDLINE_HA_TOKEN']
    legacy_token = ENV['DONEBIRD_HA_TOKEN']
    ENV['BIRDLINE_HA_TOKEN'] = 'test-token'
    ENV['DONEBIRD_HA_TOKEN'] = 'legacy-test-token'
    assert_equal 'Remembered.', @conversation.reply('Remember the call sign.')
    assert_equal 'mock-session', @conversation.thread_id
    assert_equal 'Silver Maple.', @conversation.reply('What was the call sign?')
    assert_raises(RuntimeError) { @conversation.reply('Return on a changed session.') }
  ensure
    ENV['BIRDLINE_HA_TOKEN'] = saved_token
    ENV['DONEBIRD_HA_TOKEN'] = legacy_token
  end

  def test_does_not_treat_api_error_as_a_reply
    assert_raises(RuntimeError) { @conversation.reply('fail') }
    assert_nil @conversation.thread_id
  end
end
