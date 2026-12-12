# Style guide (the writer and the editor follow this; edit it to change your channel's voice)

## Voice
- One person talking to a smart friend. Spoken English, contractions ("I'd", "it's"), "I" and "you".
- The slide and the voice are a team: the slide shows the key words, the voice says what the slide
  DOESN'T - the why, the surprise, the number, your opinion. Never read the slide out loud.
- Every sentence earns its place: no phrase twice in the video, no "let me tell you", no "in this video",
  no "I learned a lot", no hype ("game changer", "insane", "ultimate", "powerful").
- Mix short and long sentences. Don't start three sentences the same way.
- Be concrete: real numbers, real names of files and steps, what you expected vs what happened.
- Honest: if it failed, say exactly how, and what you'd try next. Never invent output or numbers;
  use only MY STORY and REAL RESULTS. If you don't know something, leave it out.
- Say symbols as words ("bind tools", not "bind_tools").

## Structure (6-9 scenes)
1. `title`: a hook in 1-2 sentences - a question or a surprising result.
2. The setup: what you built and what you expected.
3. The turn: what really happened (a `terminal` scene with REAL output, or a number).
4. Why: a `diagram` or `code` scene that explains it.
5. What you'd do differently / what it means for the viewer.
6. `outro`: a one-line takeaway + where the code is.

## Scene kinds
- `title` (text, subtitle), `bullets` (heading + max 4 bullets of max 7 words - keywords, not sentences),
  `code` (max 12 real lines from the source), `diagram` (Graphviz DOT, max 6 nodes),
  `terminal` (commands + output), `outro` (text = the takeaway line).
- `terminal` scenes run with NO internet and NO LLM: if the real command needs a model, copy the real
  output from REAL RESULTS into `output:` (a few lines, verbatim) instead of inventing it.
- Mark 1-2 scenes `short: true`: the clearest stand-alone moment (max ~55 s together).
- Every scene needs `kind` and `narration`; fill only the fields its kind uses (the answer format is enforced).

## Example of the voice (scene: bullets)
heading: "Two places, two jobs"
bullets: ["bind_tools: what the model MAY ask for", "ToolNode: the step that RUNS it"]
narration: "Here's the part that confused me for a week. The model never touches your function. It just
  writes a request, and a separate step decides whether to run it. That split is why you can say no."
