# BillCheck design


## User story

As a guy who does not fully trust the healthcare system, I want a way to double check my medical bills, so I do not get overcharged. I heard that medical bill errors are common, so I wanted to build something that can prevent these errors from affecting me.

## Design

It starts with a medical bill. A user provides an itemized bill, either as text or a PDF. A reader (LLM) then parses this data, and labels it. This gets passed to the generator agent. The generator uses four tools to analyze the bill data, to flag potential errors. Three of the tools use sql to query real CMS data, to find things like high charges, incorrect code combinations, ...etc. The remaining tool checks for any duplicates. After this step, a critic (LLM) reads these flags to decide whether to keep them or not. Once this step is done, the user selects all of the flags he or she wants to keep, and then the app creates a letter summarizing the potential errors. The app does not save the bills, and the letter is just a draft (not sent).

## Evaluation

For eval, I created 80 synthetic bills. Some didn't have errors, some had clear errors, while others no errors, but looked like they did. I tested the following on this benchmark: a plain LLM, an agent without a critic, and agent with a critic. I had each flag potential errors, and compared the results to the benchmark. I found that the plain LLM flagged 96% of the good bills, while the other two flagged 0%. One thing that surprised me was that the critic initially rejected real errors, but after fixing this, it did not change anything from the generator's output. The main limitation is the benchmark has synthetic bills, not real ones. A good next step is to get real hospital bills, for a true baseline.

## Token cost per task

The agent costs about a cent per bill on average. In total there are about 2,700 input tokens and 700 output tokens (on average). At $1.50 per million tokens for input, and $9 per million tokens for output, this comes out as (2,700 * $1.50 / 1,000,000 =  $0.00405) + (700 * $9 / 1,000,000 =  $0.0063) = $0.01035 per bill processed. 

## Metrics at scale

If I were to scale this up to many users, I would track the volume of bills processed throughout the week. I would specifically measure how many requests are happening per day, and also things like average input and output tokens, to help measure costs. 

## Risks

I was least sure the critic LLM would significantly improve the generator. After doing evaluation, I found that the critic did not even change the outcome in any of the tested bills. This leads me to wonder if the critic in this use case does actually help in the long run. A future next step to answer this would be to test a lot more bills, and see if the critic actually helps.
