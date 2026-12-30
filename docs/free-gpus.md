# Free GPUs: what we can use without the institute

**In short:** the institute will not give us a GPU (30 December 2026), and we do not need one. The main study takes about 60 hours on Kaggle, and Kaggle gives about 30 free hours a week. We have eight weeks. **So for now we use only Kaggle** (decided by the user on 30 December). Two teammates can add their own accounts [if we need them](#when-teammates-run-a-part). AMD's one-time credit is the best other offer, and we look at it again later. The replies from NVIDIA's service stay unpublished until NVIDIA says yes in writing.

Everything here was read on 30 December 2026. Offers change, so open the page again before you sign up. Nobody has signed up for anything new yet.

## What the study needs

- **Main model:** Qwen3.5-35B-A3B, about 49,300 requests, 60 hours at the speed of our [Kaggle trial](kaggle-trial-protocol.md#result).
- **Second model:** Nemotron 3.5 Lightning. In full it would take 96 hours.
- **Together that is 156 hours, or a little over five weeks of free hours.** From 18 January to 14 March there are eight. So even both models in full would fit, but with little room for breakdowns. That is why the second study stays smaller.
- **At least 24 GB of GPU memory,** better 32. The two model files have 22.0 and 19.8 GB, and the text that the model reads needs room, too.
- **Sessions of at most 12 hours.** The study stops and goes on by itself ([how](order-study-program.md#on-kaggle-in-sessions)).
- **The same machine for all timed runs of a model.** Another GPU has other reply times, and the forecast depends on them. So we cannot move a model to another host after the freeze.

## The offers

| Offer | What is free | Fits our models? | But |
| --- | --- | --- | --- |
| **[Kaggle](https://www.kaggle.com/docs/efficient-gpu-usage)** | About 30 hours a week, two T4 with 31 GB together | **Yes, tested** | No promise of hours or speed. One [account per person](https://www.kaggle.com/terms) |
| **[AMD Developer Cloud](https://www.amd.com/en/developer/resources/cloud-access/amd-developer-cloud.html)** | $100 once, about 50 hours on an MI300X with 192 GB | **Yes, by its size.** Not tested | AMD decides who gets it. It ends 30 days after it arrives. See [below](#amd-what-to-know-first) |
| [Modal](https://modal.com/pricing) | $30 of credit a month | On a larger GPU, for some hours a month | Its extra credit for research [excludes undergraduates](https://modal.com/academics). We could not see whether it needs a card |
| [Lightning AI](https://lightning.ai/pricing/) | Its pages disagree: up to 80 hours in one place, 5 credits without a card in another | A T4 is too small. An L4 has 24 GB, which is tight | Free sessions restart every four hours |
| [Google Colab](https://research.google.com/colaboratory/faq.html) | One GPU, hours not published | Too small as a rule | No promise at all, and made for work by hand in the browser |
| [Google's TPU Research Cloud](https://sites.research.google/trc/faq/) | TPUs, also for people without a university | Our server program does not run on them | It needs a Google Cloud project with billing, and storage costs money |
| IndiaAI's compute portal | Nothing. It is cheaper, not free, at about ₹65 an hour | Probably | We only found news pages about it. They say students need a letter from their faculty |

AMD also promised [100,000 free hours](https://www.amd.com/en/blogs/2025/100k-hours-free-developer-cloud-access.html) to researchers and startups in India, but in September 2025 and for one year. It has probably ended.

## What I recommend

1. **Kaggle stays the machine for the main study.** It is tested, it is free, and it is enough. The user agreed on 30 December.
2. **Kept for later: AMD's credit for a stronger second model.** Reviewers will ask whether the result holds for a better model than Qwen, which does only 18 of our 28 test tasks. With 192 GB we could try one. If that fails, Lightning on Kaggle stays the second model. **Nothing is decided and nobody has applied.** If we want it, we have to say so before the freeze.
3. **Use the credit late.** Its 30 days should cover the second model's runs, so ask for it about a week before they start. That is after the freeze. So the rules would have to name the model beforehand, and the test that it has to pass. If it fails, Lightning runs.
4. **Never open a second Kaggle account to get more hours.** The terms forbid it. A teammate may have their own, but each person has to run their part themself, and somebody should read the terms on this first.

### When teammates run a part

Two teammates offered their own Kaggle accounts. That would double or triple the free hours, so there would be time for breakdowns, and perhaps for the second model in full. **It is planned, not built** (step 4.41), and before the freeze nobody has to run anything.

- **They get one `.py` file for each part.** They put it into a new private script on Kaggle, turn on the two T4 GPUs and the internet, start it, and send back the files that it leaves. Exact steps come with the file.
- **The file fetches the rest itself:** our code from this public repository at one fixed commit, and the model. It checks every file against its hash. It contains no key and asks for none.
- **Nobody shares a token or a password.** Each person logs in to their own account and starts their own part.
- **One part goes to one person as a whole.** A part is a share of the tasks alone, or a complete session of question L2, because its forecast and its overlapping runs have to come from the same machine. We never split a session between two accounts.
- **The rules name the parts before the freeze.** A part that failed gets repeated as a whole, and we report it. Nobody picks the better one of two runs.
- **What each teammate needs by 17 January:** a Kaggle account with a verified phone number. Without it, Kaggle gives neither GPU nor internet. Also, somebody has to have read the terms (step 4.17).

### AMD: what to know first

- **Do not add a payment card.** With a card, AMD's partner charges it automatically once the credit is used up. Without one, the machine and all its data are deleted at that point. So we would copy the results off it all the time.
- **Some pages by others say that no GPU starts without a card.** AMD's own page does not say so. If it is true for us, we leave it.
- **A machine that is switched off still uses up the credit.** Only deleting it stops the clock.
- The form asks for your affiliation, what you want to do, and a public profile such as GitHub. AMD answers within a few working days.
- By AMD's page, the work that we do there belongs to us. The company that runs the machines has terms of its own, and we have not read them.

## May we use the replies from NVIDIA's service?

The e-mail to NVIDIA is sent, and there is no answer yet. The [terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf) of 19 September 2025 say:

| Question | Answer | Section |
| --- | --- | --- |
| May we test with it? | Yes, for "internal testing and evaluation" | 1.4 |
| May we give the replies to others? | No | 4.2 |
| Do the replies belong to us? | Yes, unless the model's licence says otherwise. But 4.2 still holds | 6.3 |
| Does no answer count as a yes? | Nothing in the terms says so. **We treat it as a no** | – |

So this is how we use it:

- **Now:** the pilots stay what they are, private tests that helped us to plan. The paper may say that we ran them. Whether it may show numbers from them is not settled by the terms, so we should ask that, too, if NVIDIA answers.
- **If a written yes arrives before the freeze** (17 January), I propose the pilots' best model, Inkling 2 Small, as a further model for questions L1 and L3. Not for L2, because that service slows down and refuses requests, and L2 needs steady times.
- **If it arrives later,** we could still publish the pilots' replies. New runs would then be marked as added after the freeze.
- **If it never arrives,** the study loses nothing. No main result may depend on this service.
