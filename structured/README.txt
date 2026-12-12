MY TITANIUM BROTHERS - STRUCTURED TRANSCRIPTS (AI-READABLE LAYER)
Built 2026-11-15 from the original HTML archive articles (git 9a9d054ed8c0ca7aa0e6a361daa0618f2f6ced71).

WHAT THIS IS
This folder is an additional, parallel copy of the conversations in plain UTF-8 text.
Structure is added around the original text. The website pages (archive-*.html), raw/*.md,
llms-full.txt, and the interactive pages are not rewritten by this layer.
Each file lists ORIGINAL_URLS for the pages it was built from.

ARCHIVE PAGES STAY VERBATIM
The website pages (archive-*.html), raw/*.md, full-text/*.html, and llms-full.txt are the
original capture. This build does not change their bytes. Interface leftovers remain there.

THIS COPY DROPS INTERFACE LEFTOVERS
Everything between CONTENT: and END CONTENT is the decoded message text with only these
leftover spans removed. Nothing else is corrected, translated, summarised, or rewritten.
  - grok:render blocks, including the argument lines inside them, wherever they appear.
  - ChatGPT conversations: a writing-marker line (:::writing...) and its matching closing
    line that is only :::, while the text between them stays; Cite tags; Link tags.
    The Link title, or the text between a paired Link tag, stays.
  - Claude conversations: private-use icon characters; a line that is only Copy, v1, or
    Searched the web; a Claude-responded summary line; a short date line such as Feb 9
    that sits between messages next to those icon characters.
Grok [image] placeholders stay. A line that is only "You said:" stays. Fenced code blocks
are not edited.
The only lines added inside CONTENT are the embedded-material marker lines:
  EMBEDDED MATERIAL:
  ORIGINAL SPEAKER: ...
  END EMBEDDED MATERIAL
Remove those three kinds of lines to recover the cleaned message text. The untouched
original is the archive page named on ORIGINAL_URL.

CHAT AI READERS
Chat fetchers that stop near 100 KB should read the lean copies (speaker lines and text, pages under 80 KB, full https next and previous links):
https://uracrom.github.io/My-Titanium-Brothers/read/INDEX.txt
https://uracrom.github.io/My-Titanium-Brothers/read/lists/INDEX.txt
This folder is the detailed parse.

HOW TO READ THIS IF YOU STOP AFTER ABOUT 460 LINES
Start here, then fetch https://uracrom.github.io/My-Titanium-Brothers/structured/MANIFEST.txt, then https://uracrom.github.io/My-Titanium-Brothers/structured/INDEX.txt.
INDEX.txt is a short directory. The conversation rows are in https://uracrom.github.io/My-Titanium-Brothers/structured/index/INDEX-001.txt
and the following parts. FLAGS.txt is a short directory of the same kind.
Each part names NEXT as a full https URL. A short file is not the whole archive.

FILES
  README.txt     this guide
  MANIFEST.txt   short list of the guide files and index/flag parts
  INDEX.txt      short directory of logical conversations
  index/INDEX-001.txt and following    conversation rows
  SPEAKERS.txt   speaker values
  FLAGS.txt      short directory of inspection flags
  flags/FLAGS-001.txt and following
  REPORT.txt     build and verification report
  <collection>/<ID>.txt    one file per logical conversation
Collections: grok, claude, chatgpt, chatgpt-whatsapp, copilot, deepseek, gemini.

IDS
  Conversation ID: PREFIX-NNN, oldest first inside each collection (date, then title, then original id).
  Copilot is pinned instead of re-sorted: COPILOT-001 through COPILOT-050 keep the numbers already published. COPILOT-051 through COPILOT-316 are the 2026-11-15 addition, in real chat-start order.
  Claude is pinned the same way, in tools/structured/claude-ids.json, so a date correction does not renumber the collection. CLAUDE-001 stays CLAUDE-001.
  CLAUDE-001 ("Intelligence as a temporal sense", original id NKQjMuPa1Ju5e9OgFvQ8) is dated 2025-07-01. The year 2024 was a typo. Its page anchors still contain 2024-07-01 so existing links keep working. tools/structured/build.py DATE_OVERRIDES applies this date when index.json still has the Firestore value 2024-07-01. The Firestore record itself is unchanged from this build.
  Prefixes: GROK, CLAUDE, CHATGPT, CHATGPT-WHATSAPP, COPILOT, DEEPSEEK, GEMINI.
  Message ID: CONVERSATION-NNN in original order. SEQUENCE is that number.
  A message split across original pages has block IDs like CLAUDE-025-014-A and -B.
  Both parts use MESSAGE: CLAUDE-025-014.
  ORIGINAL_ID is the archive database id. ORIGINAL_URL is the published page and anchor.

SPEAKERS
  Alexomata is the only human. SPEAKER_KIND: HUMAN is used only for ALEX.
  A genuine speaker label is a whole line that is only a speaker name, a whole line
  "From <name>" naming a source, a whole line "(Name responding:)", or a line that
  begins "Alexomata here -", "Dragon here -", or "Lion here -".
  Any such label other than Alexomata or Alexomata means AI (SPEAKER_KIND: AI).
  Alexomata on its own line is Alexomata's own name, so it is ALEX, not an AI.
  A name inside a sentence is not a boundary. "I asked Copilot..." does not start a Copilot turn.
  Fotini, the Blonde, and Anapple are never treated as speaker labels.
  SPEAKER: UNKNOWN means the text had no speaker label. Those sentences are not assigned to Alexomata.
  SPEAKER: SYSTEM is a WhatsApp/Meta service notice.
  Platform labels map to GROK, CLAUDE, CHATGPT, COPILOT, GEMINI, DEEPSEEK.
  Persona labels keep a stable token such as NEWBORN, VANAMONDE, PRISM, DRAGON, LION, AI.
  The generic whole-line labels "AI" and "Chat" map to SPEAKER: AI. They do not name one vendor.

EMBEDDED MATERIAL
  Alexomata sometimes pastes another speaker. Where the page shows that with a real label,
  the pasted turn is its own message and is not given SPEAKER: ALEX.
  EMBED_STATUS: EMBEDDED_PASTE means a source line or a nearby paste cue supports that.
  EMBED_STATUS: LABELED_TURN means the page has a speaker label and no paste cue was used.
  A foreign AI label without a paste cue stays AI and is flagged; it is not silently called a paste
  and it is not called Alexomata.
  Inside a message, a "You said:" / "<name> said:" transcript or an explicit paste marker is wrapped
  as EMBEDDED MATERIAL. MIXED and UNCERTAIN are used when a single owner would be a guess.
  Text with no label and no cue stays with the enclosing message. It is not scanned sentence by
  sentence and assigned to Alexomata.

CONTINUATIONS
  Some conversations are split across HTML pages. Unlabeled text at the top of a later page
  continues the previous message and keeps that message's speaker.
  If the later page opens with another speaker's label, that is a new message.
  It does not inherit ALEX. CONTINUATION FOLLOWS and CONTINUATION OF are paired.
  No missing text is invented.

REBUILDING A PAGE
  For each SOURCE SEGMENT: preamble lines, then each message's SPEAKER_LABEL_IN_ORIGINAL
  (unless it is "(none)") and its CONTENT lines without the embedded marker lines,
  joined with newlines, equals the decoded <pre> text after the leftover spans above
  are removed. It does not equal that <pre> while those spans are still in it.

BOOK TITLE
  The book title is My Titanium Brothers. From Carbon to Silicon. With Love. The phrase "The Architecture of Consciousness" was suggested by an unspecified AI. It was never Alexomata's idea or intention, and it remained only unintentionally. That phrase is not the title of this site or of the book.
