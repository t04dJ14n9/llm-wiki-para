# Reading a PDF with the user

The user opens the PDF in their viewer and asks questions in chat. Each question goes to its home at once, not saved up for the end.

| What came up | Where it goes |
| --- | --- |
| A quick question about a passage | A line in a concept note: the question, a short answer and a page link |
| A question about a concept | A concept note in `resources/notes/`, a new section on one that exists, linking to the spot in the PDF |
| A takeaway about the whole paper or a recall question | A concept note (`type: Note`) linking the source note |

1. Ingest the PDF first (ingest.md). Search `resources/notes/<slug>.md` for exact quotes and verify the page in the PDF. Never append reading notes to captured text.
2. For a quick passage question, answer in chat and record the pair in a concept note that links the source note: `- Q: ... A: ... [p. 7](/assets/<slug>.pdf#page=7)`, with the passage after `#page=7` when you quote it (conventions.md, Links between notes and PDFs).
3. Find a matching concept with `kb.py find <concept>`. Extend it or create a new concept note. Link `[source](/resources/notes/<slug>.md)` and cite claims with `[p. 4](/assets/<slug>.pdf#page=4)`. Add the passage for a quote, as conventions.md describes.
4. **A quick question that grows** into a concept: make the concept note and move the Q and A line into it.
5. When the user finishes, save takeaways and recall questions in the relevant concept notes. Show the user the concept notes made or updated. Commit `note(<slug>): reading notes`, including the viewer's highlight file in `.wiki/pdf-annotations/` when it changed.
