/** The keyboard: English letters with the Urdu letter that sounds like them, as on Urdu typewriters. */
export type Key = { en: string; ur: string };

const row = (en: string, ur: string): Key[] => {
  const urdu = [...ur];
  return [...en].map((letter, i) => ({ en: letter, ur: urdu[i] ?? letter }));
};

export const ROWS: Key[][] = [
  row("qwertyuiop", "قوےرتیءٹہپ"),
  row("asdfghjkl", "اسدفگحجکل"),
  row("zxcvbnm,.?", "زشچطبنم،۔؟"),
];

/** Which key was struck, for either alphabet. */
export function struckKey(character: string): string | null {
  const wanted = character.toLowerCase();
  return ROWS.flat().find((key) => key.en === wanted || key.ur === wanted)?.en ?? null;
}
