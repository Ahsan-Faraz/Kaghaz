/** Why the scan stopped a file, for someone who doesn't know its rules. */
const REASONS: Record<string, string> = {
  cancels_instructions: "Tells a reader to ignore its instructions",
  addresses_an_ai: "Speaks to an AI, not to a person",
  asks_for_hidden_data: "Asks for hidden or other people's data",
  imitates_chat_markup: "Imitates the code used in AI chats",
  controls_this_app: "Tries to steer Kaghaz itself",
  hidden_characters: "Has invisible characters between the letters",
  hidden_text_no_contrast: "Is hidden: same colour as the page",
  hidden_text_tiny: "Is hidden: too small to read",
  hidden_text_off_page: "Is hidden: outside the edge of the page",
  model_suspects: "Looked planted to the AI model. The model is often unsure",
};

export const reason = (rule: string) => REASONS[rule] ?? "Looks planted";
