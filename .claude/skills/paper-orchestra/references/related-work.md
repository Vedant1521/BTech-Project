# Related work and introduction

Adapted and changed from the literature steps and the scoring sheet of PaperOrchestra ([source and licence](../SKILL.md)).

## Search

1. **Two kinds of search.** For the introduction: why the problem matters, surveys, the works that founded the field. For related work: the closest methods, recent ones too.
2. **Group the closest works by method,** two to four groups. For each group write down:
   - what the group does, and its best recent papers
   - which limit we suspect. **This is a guess until a paper shows it**
   - two or three narrow searches that could confirm the limit, and one that could refute it
   - how our work differs
3. **Look for the paper that kills our claim.** Search in the words of other fields as well, such as databases, distributed systems and testing.
4. **Set a date.** Note the day of the search. A paper that came out while we were working is concurrent work. Say so, and do not call it a weaker predecessor.

Searches go to public services. Do not put unpublished results, names or passages of the draft into them.

## Check every source

A paper enters `references.bib` only if all of this holds. ICSE rejects papers with invented references without a review.

- [ ] **It exists.** Title, authors, year and venue agree with the publisher, arXiv or Crossref. A search result or a model's memory is not enough.
- [ ] **It is the right one:** the original paper of a data set or a method, and the published version if there is one.
- [ ] **Somebody opened the part that we write about.** Note the section, table or page. If only the abstract was read, write that into the note, and claim no more than that.
- [ ] **Our sentence is what it says.** Read the sentence and the source once more, side by side.

## Write

- **Compare, do not list.** "A, B and C repair conflicts after they happen. We foretell them" says more than three summaries.
- **Give the closest work its best case.** Say what it does better than ours.
- **Say "better than" only about systems that we ran** on the same tasks. All others are related, concurrent or complementary.
- **No sentence about "the first"** without the date and the limits of the search.

## Check the result

Read only the introduction and related work, as a reviewer who wants to reject. Quote the text for every point.

| Question | Warning sign |
| --- | --- |
| Are all important lines of work there? | A group with only old papers, or only preprints |
| Is each citation needed? | Long chains such as [3–14] |
| Does it compare and weigh? | One paper per sentence, without a "but" |
| Is the gap shown by sources? | "Little work exists" without a search |
| Is the difference to the **closest** paper exact? | It only names what we have, not what they lack |
| Do important claims have a source? | Numbers or "it is well known" without one |

If the text mostly retells papers, or claims novelty without the closest work next to it, it is not finished, however many citations it has.
