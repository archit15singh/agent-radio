# frozen_string_literal: true

module AgentRadioConfig
  PREFIXES = %w[AGENT_RADIO BIRDLINE DONEBIRD].freeze

  module_function

  def env(key)
    PREFIXES.map { |prefix| ENV["#{prefix}_#{key}"] }.find { |value| !value.nil? }
  end

  def take_token
    PREFIXES.map { |prefix| ENV.delete("#{prefix}_BRIDGE_TOKEN") }.find { |value| !value.nil? }
  end

  def state_dir
    root = File.join(Dir.home, 'Library', 'Application Support')
    current = File.join(root, 'Agent Radio')
    existing = [current, File.join(root, 'Donebird'), File.join(root, 'Birdline')].find do |directory|
      File.directory?(directory)
    end
    env('STATE_DIR') || existing || current
  end
end
