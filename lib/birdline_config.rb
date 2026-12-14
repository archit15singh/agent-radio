# frozen_string_literal: true

module BirdlineConfig
  module_function

  def env(key)
    ENV.fetch("BIRDLINE_#{key}") { ENV["DONEBIRD_#{key}"] }
  end

  def take_token
    token = ENV.delete('BIRDLINE_BRIDGE_TOKEN')
    legacy_token = ENV.delete('DONEBIRD_BRIDGE_TOKEN')
    token || legacy_token
  end

  def state_dir
    root = File.join(Dir.home, 'Library', 'Application Support')
    old_dir = File.join(root, 'Donebird')
    env('STATE_DIR') || (File.directory?(old_dir) ? old_dir : File.join(root, 'Birdline'))
  end
end
