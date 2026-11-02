# TraceRT knowledge management

## Adding knowledge

Add a Markdown or plain-text document through Knowledge. Supply a descriptive title and version. TraceRT splits the document into passages and makes them available for full-text retrieval. The initial release accepts text rather than PDF or scanned images.

## Version-specific questions

Choose a version in Ask to restrict retrieval to that document version. Leave the selection at All versions for a broader search. If documents contradict one another, check their versions and verify the original source before applying a fix.

## Deleting knowledge

Deleting a document removes its passages from the search index in the same database transaction. New answers will no longer retrieve the deleted document. Historical runs retain the evidence that was available at their execution time; they are a record of past answers, not a current search result.
