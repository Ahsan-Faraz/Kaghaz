/** Arabic-script text is shown right to left in the Urdu face. */
export const isUrdu = (text: string) => /[\u0600-\u06FF]/.test(text);

/** Attributes for text whose language is only known at run time. */
export const textLanguage = (text: string) =>
  isUrdu(text) ? ({ lang: "ur", dir: "rtl" } as const) : ({ dir: "ltr" } as const);

/** "2 March 2021" for a date without a time. */
export const longDate = (day: string) =>
  new Intl.DateTimeFormat("en-GB", { dateStyle: "long", timeZone: "UTC" }).format(new Date(day));

/** The day in Pakistan on which something happened. */
export const dayOf = (moment: string) =>
  new Intl.DateTimeFormat("en-GB", { dateStyle: "long", timeZone: "Asia/Karachi" }).format(
    new Date(moment),
  );

/** The time in Pakistan at which something happened: "14:05". */
export const timeOf = (moment: string) =>
  new Intl.DateTimeFormat("en-GB", { timeStyle: "short", timeZone: "Asia/Karachi" }).format(
    new Date(moment),
  );
