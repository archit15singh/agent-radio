# Echo-to-Mac Computer Use options

On December 14, 2026, we compared ways to send an Echo utterance to Codex, operate an app on the Mac mini, and speak the result. The Echo supplies the microphone, wake or action button, and speaker. Echo Dot Assist sends audio to Home Assistant. Codex and the desktop driver run on the Mac that owns the target app. [Echo Dot Assist](https://github.com/Gamer92000/echo-dot-assist)

## Top three

| Rank | Architecture | When to use it | Evidence on this Mac mini |
| --- | --- | --- | --- |
| 1 | Echo → Agent Radio → local Codex App Server → app-scoped Peekaboo. Herdr hosts a Codex terminal connected to that App Server. | Best fit for hands-free Echo commands to desktop apps while the Mac is unlocked. Agent Radio gets structured events and Herdr gives the user a console into the same thread. | A disposable virtual Echo run transcribed the Calculator request. Codex opened the app and read the display. Herdr showed both tool calls and the result. The satellite spoke “Calculator displays 5.” [App Server](https://learn.chatgpt.com/docs/app-server#connect-the-cli-terminal-ui) · [Peekaboo MCP](https://peekaboo.sh/MCP.html) · [Herdr Core](https://herdr.dev/core/) |
| 2 | ChatGPT Voice on a paired iPhone → desktop Codex → OpenAI Computer Use. The existing Echo draft handoff can also open a prompt in the desktop app. | Best first-party path for native approvals or approved locked-Mac use where available. The Echo draft needs a person to send it. | The earlier virtual Echo run verified the draft delivery request and spoken acknowledgement. Paired iPhone Voice and native locked use were not tested here. [ChatGPT Voice](https://learn.chatgpt.com/docs/features/voice) · [Remote connections](https://learn.chatgpt.com/docs/remote-connections) · [Locked use](https://learn.chatgpt.com/docs/computer-use#locked-use) |
| 3 | Echo → Agent Radio → fixed app APIs or Apple Shortcuts for known actions, or headless Playwright for web tasks. | Best for repeatable work with predictable input and output. Headless browser automation can work while the Mac GUI is locked. | Local Playwright clicked a fixture button and read 13 in headless Chromium while macOS was locked. The Shortcuts command interface was present. No personal shortcut was run. [Playwright MCP](https://playwright.dev/mcp/installation) · [Shortcuts CLI](https://support.apple.com/guide/shortcuts-mac/run-shortcuts-from-the-command-line-apd455c82f02/mac) |

## Competing explanations

- **Herdr itself supplies Computer Use.** Herdr delivered text to two standalone Codex TUI probes, where it stayed queued at startup. Bare App Server had previously listed the native Computer Use connector, while an actual standalone turn had no native desktop tool. The successful configuration used a separate desktop driver and a Herdr client attached to its Codex App Server. Tool discovery, prompt delivery, and actual desktop access are separate checks. [OpenAI Computer Use](https://learn.chatgpt.com/docs/computer-use) · [First-class CLI request](https://github.com/openai/codex/issues/20851)
- **Agent Radio and Herdr must run separate Codex sessions.** A disposable Herdr Core 0.1.21 hosted a Codex 0.170.0 TUI attached to a private App Server Unix socket. The API started a test turn and both clients showed the same completed reply. The two-client test also passed with real Calculator tools. On this Codex version the remote TUI rejects the no-daemon flag, so this test used the remote flag alone. Concurrent input and multi-client approval ownership are unverified. [App Server transports](https://learn.chatgpt.com/docs/app-server#protocol)
- **Any permission failure means the desktop tool is missing.** Three controls separated tool availability from approval and desktop state. First, live Codex identified the two Calculator tools and the default App Server policy emitted approval requests. Next, with process-local prior approval for two no-argument Calculator tools, Codex reached the provider. WindowServer listed Calculator, but exact capture reported that macOS was locked. On the unlocked rerun, Codex opened the app and read the display. Peekaboo 4.9.12 was a checksum-verified, Developer ID-signed release and reported the existing Screen Recording and Accessibility grants. We did not change macOS permissions. [MCP tool approval configuration](https://learn.chatgpt.com/docs/extend/mcp) · [Peekaboo permissions](https://peekaboo.sh/permissions.html)

## Other routes evaluated

| Route | Fit and test status |
| --- | --- |
| Echo → Herdr prompt injection → Codex CLI with the same MCP | Useful for steering a specific existing terminal. Tested delivery, which reached queued input in two standalone starts without an observed completed turn. Use App Server for unambiguous submission and result events. [Herdr Core](https://herdr.dev/core/) |
| Echo → Codex CLI or SDK → scoped MCP | Viable for one-shot work. Live CLI found and invoked both tools when explicitly scoped for the test. Its default noninteractive policy rejected per-tool approval requests. The App Server route can surface approvals to a client. [Codex SDK](https://learn.chatgpt.com/docs/codex-sdk) |
| Microsoft HCU, TandemClick, other macOS MCPs | Relevant alternate drivers. HCU's published artifact was Linux-only and its macOS build requires Go and Swift. Go was absent. TandemClick is a commercial beta. These and mac-cua were evaluated from upstream sources without installing or granting permissions. [Microsoft HCU](https://github.com/microsoft/Hybrid-Computer-Use) · [TandemClick](https://tandemclick.com/guides/codex-cli-computer-use/) · [mac-cua](https://github.com/hyprcat/mac-cua) |
| OpenAI Responses Computer Use with a custom browser, VM, or desktop driver | Gives control of the tool loop and requires us to manage the driver, permissions, and associated API usage. A VM or cloud desktop controls its own apps. Documentation review only. [OpenAI Responses Computer Use](https://developers.openai.com/api/docs/guides/tools-computer-use) |
| Stock Alexa custom skill | Keeps stock Echo firmware and moves voice ingress to Alexa with public HTTPS or Lambda. Documentation review only. No service was created. [Alexa hosting](https://developer.amazon.com/en-US/docs/alexa/custom-skills/host-a-custom-skill-as-a-web-service.html) |
| UI scripting to submit a desktop draft or private Computer Use helper calls | Excluded from the pilot. The native product keeps ChatGPT, terminals, and system permission prompts outside Computer Use control. [OpenAI Computer Use limits](https://learn.chatgpt.com/docs/computer-use#safety-guidance) |

The initial virtual Echo run used a disposable checkout and a Calculator-only adapter. Both operations succeeded and the captured satellite reply contains 2.096 seconds of audio. The implementation now uses the bridge's opt-in Computer Use mode and a private local App Server. Herdr can observe the thread while Agent Radio owns voice submission. Physical Echo acceptance remains open.

## Multi-app verification

The next Mac mini run used a disposable Codex configuration with fixed tools for five targets. It reused the signed Peekaboo driver. Each browser case used its own temporary Brave profile.

| Target | Test and observed result |
| --- | --- |
| DaVinci Resolve 21.2.1 | Initial exact-window accessibility read was incomplete, and exact-window capture selected a blank compositor surface. An app-level accessibility read located the actual Project Manager and its New Project control. A separate native Computer Use check clicked New Project, observed the creation dialog, clicked Cancel, and verified the return to Project Manager. |
| Brave | The temporary browser opened the local page. The default Chromium renderer exposed the app chrome but missed the page button. With renderer accessibility enabled in a disposable profile, the driver clicked the fixture button and read the resulting status, COBALT-18. |
| LinkedIn | Brave displayed “LinkedIn” and “Job Search” on the public Jobs page in a temporary browser profile. The check was read-only. |
| TextEdit | Codex opened the disposable text document and read the accessibility marker ORCHID-73. |
| Preview | Codex opened the disposable PDF and read JUNIPER-29 using exact-window capture and OCR. |

The virtual Echo replay transcribed all five target names. Its final run opened Resolve's Project Manager, clicked the Brave fixture, and read both documents. The same run navigated Brave to the public About LinkedIn page, where the desktop driver exposed only the window title. The virtual satellite spoke the four successful checks and the LinkedIn failure, which the harness captured as a WAV. A separate Playwright run read the public About page's company-information heading in headless Brave. This provides a browser-specific fallback for LinkedIn content when the native accessibility path is incomplete. [About LinkedIn](https://about.linkedin.com/)

## Bridge verification

The shipped bridge mode uses Peekaboo for Calculator, Resolve, and the local Brave click fixture. Its public LinkedIn check uses Playwright in signed-out Brave. The virtual Echo heard the LinkedIn request and spoke that Brave verified the public page. An independent authenticated HTTP run attached Herdr to that same Codex thread and confirmed that it displayed the tool result. The physical Mac was locked during these release checks. The bridge reported that state for Calculator, and its native-app action tests used fixture readbacks. The earlier unlocked native app observations are recorded above.
