"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { heldQuery } from "./queries";

/** What only an admin can do. */
export function AdminHome() {
  const { data: held, error } = useQuery(heldQuery);
  const waiting = held?.length ?? 0;
  const tasks = [
    {
      href: "/admin/held-files",
      name: "Held files",
      about: "Uploads that seem to contain instructions for the AI. You decide if they're read.",
      state: held && (waiting === 0 ? "Nothing waiting" : `${waiting} waiting`),
    },
    {
      href: "/mistakes",
      name: "Reported mistakes",
      about: "Answers someone marked as wrong. A confirmed mistake becomes a test.",
    },
    {
      href: "/admin/people",
      name: "People",
      about: "Add someone to your firm, change what they may do, or turn off their account.",
    },
    {
      href: "/admin/keys",
      name: "Keys",
      about: "Let another program, such as Claude Desktop, look things up in Kaghaz.",
    },
    {
      href: "/admin/activity",
      name: "Activity",
      about: "Who did what in your firm, and when.",
    },
  ];
  return (
    <div className="gutter mx-auto w-full max-w-5xl pt-8 pb-20">
      <h1 className="text-4xl sm:text-5xl">Admin</h1>
      {error ? (
        <p role="alert" className="text-ribbon mt-8 font-bold">
          {error.message}
        </p>
      ) : (
        <ul className="mt-8 grid gap-4">
          {tasks.map(({ href, name, about, state }) => (
            <li key={href} className="sheet px-5 py-6 sm:px-8">
              <h2 className="text-2xl">
                <Link href={href} className="underline underline-offset-4">
                  {name}
                </Link>
              </h2>
              <p className="mt-2">{about}</p>
              {state && <p className="mt-2 font-bold">{state}</p>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
