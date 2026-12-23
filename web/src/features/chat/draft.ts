/** Carries a question from the landing page to the Ask page. Never in the URL: it may hold personal details. */
const KEY = "kaghaz-question";

export const keepQuestion = (question: string) => sessionStorage.setItem(KEY, question);

export function takeQuestion(): string {
  const question = sessionStorage.getItem(KEY) ?? "";
  sessionStorage.removeItem(KEY);
  return question;
}
