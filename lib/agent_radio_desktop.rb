# frozen_string_literal: true

require 'uri'

module AgentRadioDesktop
  module_function

  def draft_url(request)
    prompt = "Use ChatGPT Computer Use for this request. Reply briefly with what you verified.\n\n#{request}"
    "codex://threads/new?#{URI.encode_www_form(prompt: prompt)}"
  end

  def open_draft(request)
    system('/usr/bin/open', '-b', 'com.openai.codex', draft_url(request), out: File::NULL, err: File::NULL)
  end
end
