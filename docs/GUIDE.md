# How to use Kaghaz

Kaghaz must be running ([how to start it](../README.md#run-it-yourself)). Open http://localhost:3000.

**General information only. Not legal or tax advice. Verify with a qualified tax advisor.** Kaghaz makes mistakes, so open the page behind each answer before you use it.

## Open an account

Choose **Sign in**, then open an account. It exists only on your computer, and it makes you the admin of your own firm. There is no password reset yet, so keep the password safe.

## Ask a question

1. Open **Ask** and type in English, Urdu or Roman Urdu.
2. Name the tax year if it matters: "in tax year 2024". Without one, Kaghaz uses the current year and says so.
3. Press **Ask**. An answer took 29 to 61 seconds on the test laptop.
4. Press a number beside a sentence. The official page opens with the lines marked.

- **"No answer"** means it did not find enough in the law. Ask again with more detail, such as the section, the kind of payment or the year.
- **"One question first"** means your answer depends on something you left out, such as a medical allowance in a salary. Choose an answer and it carries on. Code works out salary tax, not the AI.
- **A red warning** means a court struck down the section you asked about.
- **To compare two years,** ask one question for each year.

Leave out names, ID card and account numbers.

## Understand a tax notice

1. Open **Notices**, choose the PDF and press **Add notice**.
2. When it has been read, open it. You see the days left, the amount, what it asks for, the sections it names and what they mean.
3. For Urdu or Roman Urdu, change **Explain it in** and press **Read the notice again**.
4. Press **Draft a reply** for a letter with blanks. Fill them in, have an advisor check it, and copy the text before you leave the page. Kaghaz never sends it.

Check the deadline and the amount against the paper itself.

## Give it a bigger task

1. Open **Tasks**, write the task, and choose a notice if it is about one.
2. Press **Start the task** and watch each step.
3. Before it drafts a reply, it stops and asks. Choose **Yes, draft it** or **No, leave it out**.

It stops after 8 steps, and it cannot send anything. [How the agent works](FEATURES.md#the-agent).

## Search court judgments

1. Open **Judgments** and describe the case in your own words, or fill in a section, topic or court.
2. Press **see it on the page** under a case to read the court's own paragraph.
3. To add a case of your own, open **Add a case file of your own**. Only your firm can find it. Check the court, number and date that Kaghaz read from it.

A new installation has no published judgments: [how to add them](FEATURES.md#court-judgments).

## Read the law itself

**Law library** lists every document and edition Kaghaz holds. Open one to read its pages.

## Report a wrong answer

Press **Wrong answer?** under an answer, say what is wrong, and press **Report answer**. An admin opens **Admin → Reported mistakes**, enters the right answer and the words in the law, and presses **Find what failed**. Kaghaz suggests a cause and the admin decides. **Save test case** gives a file that can join the permanent tests: [how](FEATURES.md#every-mistake-becomes-a-test).

## Run your firm (admins)

| Page under **Admin** | What you do there |
|---|---|
| **People** | Add someone by email and give them the password yourself; it is shown once. Change a role, or turn off an account. |
| **Keys** | Make a key for a program such as Claude Desktop. It can only read. Cancel it at any time. |
| **Held files** | See uploads that contain text meant for an AI. Look at the page, then choose **It's harmless** or **Reject it**. Honest letters can be held by mistake. |
| **Reported mistakes** | Review wrong answers. |
| **Activity** | See who did what. Entries can't be changed or deleted in the app. |

| Role | May |
|---|---|
| Viewer | ask questions and read the firm's notices |
| Consultant | also add notices and case files, and draft replies |
| Admin | also manage people, keys, held files and reported mistakes |

## Use it from Claude Desktop

Claude can look things up in your Kaghaz with a key: [how to set it up](../README.md#use-it-from-claude-desktop). What Claude reads leaves your computer and goes to Anthropic. A key reads only the law unless you also allow notices.

## See how often it is right

**Test results** shows the scores and what still goes wrong. A tax professional has not reviewed the questions yet.
