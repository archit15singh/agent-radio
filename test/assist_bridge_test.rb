# frozen_string_literal: true

require 'json'
require 'minitest/autorun'
require 'net/http'
require 'open3'
require 'securerandom'
require 'timeout'

class AssistBridgeTest < Minitest::Test
  def setup
    @token = SecureRandom.hex(24)
    executable = File.expand_path('../donebird-assist', __dir__)
    @stdin, @stdout, @stderr, @process = Open3.popen3(
      {'DONEBIRD_BRIDGE_TOKEN' => @token}, executable, '--port', '0'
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
    response = post(JSON.generate(text: 'check Donebird'))
    assert_equal '200', response.code
    assert_equal 'Donebird syntax check passed.', JSON.parse(response.body).fetch('reply')
  end

  def test_offline_free_text
    response = post(JSON.generate(text: 'Read "this" back.'))
    assert_equal '200', response.code
    assert_equal 'I heard: Read "this" back.', JSON.parse(response.body).fetch('reply')
  end

  def test_rejects_wrong_token
    assert_equal '401', post('{"text":"check Donebird"}', token: 'incorrect').code
  end

  def test_offline_status_and_task_request
    response = post(JSON.generate(text: 'Donebird status'))
    assert_equal '200', response.code
    assert_equal 'Donebird is in demo mode.', JSON.parse(response.body).fetch('reply')
    assert_equal '422', post(JSON.generate(text: 'Start a task', background: true)).code
  end

  def test_rejects_invalid_or_oversized_input
    assert_equal '400', post('[').code
    assert_equal '400', post('{"text":null}').code
    assert_equal '400', post('{"text":" "}').code
    assert_equal '400', post(JSON.generate(text: 'x' * 1_001)).code
    assert_equal '413', post(JSON.generate(text: 'x' * 8_193)).code
    assert_equal '415', post('check Donebird', content_type: 'text/plain').code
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
