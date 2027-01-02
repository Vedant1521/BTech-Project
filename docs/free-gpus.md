# Free GPUs: what we can use without the institute

**In short:** the institute will not give us a GPU (30 December 2026), and we do not need one. The main study takes about 68 hours on Kaggle, and Kaggle gives about 30 free hours a week. We have six weeks from 1 February on. **So for now we use only Kaggle** (decided by the user on 30 December). Two teammates can add their own accounts [if we need them](#when-teammates-run-a-part). AMD's one-time credit is the best other offer, and we look at it again later. The replies from NVIDIA's service stay unpublished until NVIDIA says yes in writing.

Everything here was read on 30 December 2026. Offers change, so open the page again before you sign up. Nobody has signed up for anything new yet.

## What the study needs

- **Main model:** Qwen3.5-35B-A3B, about 55,300 requests, 68 hours at the speed of our [Kaggle trial](kaggle-trial-protocol.md#result).
- **Second model:** Nemotron 3.5 Lightning. Its smaller study takes [26 to 28 hours](order-study-rules-draft.md#the-second-model). In full it would be more than 96.
- **Together that is about 96 hours, or a little over three weeks of free hours.** From 1 February to 14 March there are six. Both models in full would need almost all six, with no room for breakdowns. That is why the second study stays smaller.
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

Two teammates offered their own Kaggle accounts. That would double or triple the free hours, so there would be time for breakdowns, and perhaps for the second model in full. **The program for it is built** (step 4.41), and on 31 December a [real Kaggle machine](order-study-program.md#on-real-kaggle-machines) ran such a file without a GPU and without a model. Before the freeze nobody has to run anything.

- **One part is one complete session of question L2,** about two and a half hours of GPU time. There are ten of them, and each one needs its own start of a machine. Its forecast and its overlapping runs have to come from the same machine, so we never split a session between two accounts.
- **All other stages stay on one account.** Each of them needs the replies of the stages before, so we would have to hand replies around. The tasks alone need about 22 hours, and that fits into one week.
- **Each part is one `.py` file.** It fetches our code and the three benchmarks from their public repositories at fixed commits, and the model from its public page. It checks every file against its hash.
- **Nobody shares a token or a password.** The file contains no key and no reply, and it asks for none.
- **The rules name the parts before the freeze.** A part that failed gets repeated as a whole, and we report it. Nobody picks the better one of two runs, and the program refuses a second result.
- **What each teammate needs by 31 January:** a Kaggle account with a verified phone number. Without it, Kaggle gives neither GPU nor internet. Also, somebody has to have read the terms (step 4.17).

**For the teammate.** These steps are also at the top of the file:

1. On kaggle.com, create a new notebook, and keep it private. Then choose **File > Editor Type > Script.**
2. Delete everything in the editor, and paste the whole file.
3. In the settings, turn on **Internet**, and choose the accelerator **GPU T4 x2.**
4. Do not press Run. Press **Save Version**, and choose **Save & Run All.** Now you can close the page.
5. When it has ended, open the version. The last lines of its log say whether it finished.
6. Download the one zip file under **Output**, and send it back directly. If there is none, Kaggle ended the run by force. Then just say so. Please do not put it anywhere public, because it holds the model's replies. That is also why the notebook has to stay private.

Start it once only, also if it fails, and then send back what it left. The one exception: if the last lines say `THE MODEL WAS NOT ASKED YET`, change what they name, for example a missing GPU, and start it again.

*Steps 1, 3 and 4 follow [Kaggle's help page](https://www.kaggle.com/docs/notebooks), read on 30 December. We did not find there what the accelerator and the button for the download are called today, so these names may differ a little.*

**For us,** on the Mac where the study's results are. The last commit has to be on GitHub, because the file fetches it from there:

```bash
PYTHONPATH=src .venv/bin/python scripts/kaggle_parts.py make study --l2-session 3
```

```bash
PYTHONPATH=src .venv/bin/python scripts/kaggle_parts.py take-in study results-l2-session-3-attempt-1.zip
```

```bash
PYTHONPATH=src .venv/bin/python scripts/kaggle_parts.py state study
```

The first command writes the file for the teammate, the second one checks what came back, and the third one says who makes which session. [How it works](order-study-program.md#parts-that-teammates-make) has the details.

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
- **If a written yes arrives before the freeze** (planned for 31 January), I propose the pilots' best model, Inkling 2 Small, as a further model for questions L1 and L3. Not for L2, because that service slows down and refuses requests, and L2 needs steady times.
- **If it arrives later,** we could still publish the pilots' replies. New runs would then be marked as added after the freeze.
- **If it never arrives,** the study loses nothing. No main result may depend on this service.
