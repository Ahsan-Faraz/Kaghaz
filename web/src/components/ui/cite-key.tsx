import { cn } from "@/lib/utils";

const LOOK =
  "border-ribbon text-ribbon inline-flex size-7 items-center justify-center rounded-full border-2 bg-white align-middle font-typed text-sm leading-none font-bold";

/** A source number, drawn as a typewriter key in ribbon red. */
export function CiteKey({ number }: { number: number }) {
  return (
    <span dir="ltr" className={LOOK}>
      {number}
    </span>
  );
}

/** The same key as a button that opens the source. */
export function CiteButton({
  number,
  open,
  onOpen,
}: {
  number: number;
  open: boolean;
  onOpen: () => void;
}) {
  return (
    <button
      type="button"
      dir="ltr"
      aria-label={`Show source ${number}`}
      aria-pressed={open}
      onClick={onOpen}
      className={cn(
        LOOK,
        "aria-pressed:bg-ribbon mx-0.5 shadow-[0_3px_0_var(--color-ribbon)] active:translate-y-0.5 active:shadow-none aria-pressed:text-white",
      )}
    >
      {number}
    </button>
  );
}
