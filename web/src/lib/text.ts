/** Arabic-script text is shown right to left in the Urdu face. */
export const isUrdu = (text: string) => /[\u0600-\u06FF]/.test(text);

/** Attributes for text whose language is only known at run time. */
export const textLanguage = (text: string) =>
  isUrdu(text) ? ({ lang: "ur", dir: "rtl" } as const) : ({ dir: "ltr" } as const);
