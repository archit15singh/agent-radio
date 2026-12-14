# frozen_string_literal: true

require 'json'
require 'minitest/autorun'
require 'net/http'
require 'open3'
require 'securerandom'
require 'timeout'
require_relative '../lib/agent_radio_desktop'

class AssistBridgeTest < Minitest::Test
  def setup
    @token = SecureRandom.hex(24)
    executable = File.expand_path('../agent-radio-assist', __dir__)
    @stdin, @stdout, @stderr, @process = Open3.popen3(
      {'AGENT_RADIO_BRIDGE_TOKEN' => @token}, executable, '--port', '0'
    )
    address = Timeout.timeout(5) { @stdout.gets }
    @port = address.to_s[%r{http://127\.0\.0\.1:(\d+)/v1/assist}, 1]
    assert @port, 'Expected a loopback listener'
  end

  def teardown
    Process.kill('TERM', @process.pid) if @process.alive?
    Timeout.timeout(5) { @process.value }
    [@stdin, @stdout, @stderr].each(&:close)
  end

  def test_fixed_local_check
    response = post(JSON.generate(text: 'check Agent Radio'))
    assert_equal '200', response.code
    assert_equal 'Agent Radio syntax check passed.', JSON.parse(response.body).fetch('reply')
  end

  def test_accepts_alternative_spellings_and_legacy_phrases
    ['check AgentRadio', 'check Birdline', 'check Bird Line', 'check Donebird'].each do |text|
      response = post(JSON.generate(text: text))
      assert_equal '200', response.code
      assert_equal 'Agent Radio syntax check passed.', JSON.parse(response.body).fetch('reply')
    end
    response = post(JSON.generate(text: 'Donebird status'))
    assert_equal 'Agent Radio is in demo mode.', JSON.parse(response.body).fetch('reply')
  end

  def test_offline_free_text
    response = post(JSON.generate(text: 'Read "this" back.'))
    assert_equal '200', response.code
    assert_equal 'I heard: Read "this" back.', JSON.parse(response.body).fetch('reply')
  end

  def test_rejects_wrong_token
    assert_equal '401', post('{"text":"check Agent Radio"}', token: 'incorrect').code
  end

  def test_offline_status_and_task_request
    response = post(JSON.generate(text: 'Agent Radio status'))
    assert_equal '200', response.code
    assert_equal 'Agent Radio is in demo mode.', JSON.parse(response.body).fetch('reply')
    assert_equal '422', post(JSON.generate(text: 'Start a task', background: true)).code
  end

  def test_desktop_requires_opt_in_and_authentication
    body = JSON.generate(text: 'Use Computer Use to open Calculator.', background: true)
    assert_equal '401', post(body, token: 'incorrect').code
    response = post(body)
    assert_equal '200', response.code
    assert_match(/Computer Use handoff is disabled/, JSON.parse(response.body).fetch('reply'))
    assert_equal 'Agent Radio is in demo mode.',
                 JSON.parse(post('{"text":"Agent Radio status"}').body).fetch('reply')
  end

  def test_native_desktop_draft_preserves_the_signed_in_browser_request
    request = 'In my signed-in Brave profile, open LinkedIn Jobs & use the term "Ruby + Swift".'
    url = URI.parse(AgentRadioDesktop.draft_url(request))
    assert_equal ['codex', 'threads', '/new'], [url.scheme, url.host, url.path]
    assert_equal [
      ['prompt', "Use ChatGPT Computer Use for this request. Reply briefly with what you verified.\n\n#{request}"]
    ], URI.decode_www_form(url.query)
  end

  def test_rejects_invalid_or_oversized_input
    assert_equal '400', post('[').code
    assert_equal '400', post('{"text":null}').code
    assert_equal '400', post('{"text":" "}').code
    assert_equal '400', post(JSON.generate(text: 'x' * 1_001)).code
    assert_equal '413', post(JSON.generate(text: 'x' * 8_193)).code
    assert_equal '415', post('check Agent Radio', content_type: 'text/plain').code
  end

  private

  def post(body, token: @token, content_type: 'application/json')
    request = Net::HTTP::Post.new('/v1/assist')
    request['Authorization'] = "Bearer #{token}"
    request['Content-Type'] = content_type
    request.body = body
    Net::HTTP.new('127.0.0.1', @port.to_i, nil).start do |http|
      http.request(request)
    end
  end
end
