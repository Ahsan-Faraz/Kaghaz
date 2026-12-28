"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import type { Person, Role } from "@/lib/api/client";
import { meQuery } from "@/lib/auth/me";
import { dayOf } from "@/lib/text";

import { AdminPage } from "./admin-page";
import { ConfirmButton } from "./confirm-button";
import { addPerson, changePerson, peopleQuery } from "./queries";
import { ShownOnce } from "./shown-once";
import { ROLES } from "./words";

const ROLE_ORDER: Role[] = ["viewer", "consultant", "admin"];
const FIELD = "border-ink mt-2 block min-h-11 w-full max-w-md border-2 bg-white px-3";

/** Who belongs to the firm, and what each of them may do. */
export function People() {
  const { data: people, error } = useQuery(peopleQuery);
  const { data: me } = useQuery(meQuery);
  return (
    <AdminPage
      title="People"
      intro="Everyone here belongs to your firm and sees the same notices. A role decides what they may do."
      error={error}
    >
      {people && <AddPerson />}
      {!people && (
        <p role="status" className="mt-8">
          Fetching the list…
        </p>
      )}
      {people && people.items.length > 0 && (
        <ul aria-label="People" className="mt-8 grid gap-4">
          {people.items.map((person) => (
            <li key={person.id} className="sheet px-5 py-5 sm:px-8">
              <PersonRow person={person} isMe={person.id === me?.id} />
            </li>
          ))}
        </ul>
      )}
      {people?.next_cursor && <p className="mt-4">Only the newest 100 people are shown.</p>}
    </AdminPage>
  );
}

function AddPerson() {
  const cache = useQueryClient();
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("viewer");
  const add = useMutation({
    mutationFn: addPerson,
    gcTime: 0, // the password must not stay in the cache
    onSuccess: async () => {
      setEmail("");
      await cache.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  if (add.data)
    return (
      <ShownOnce
        heading={`${add.data.email} can sign in now`}
        secret={add.data.password}
        onDone={add.reset}
      >
        <p>
          Give them this password yourself. Kaghaz sends no email, can&apos;t show the password
          again, and has no way to change it yet.
        </p>
      </ShownOnce>
    );
  return (
    <form
      className="sheet mt-8 grid gap-5 px-5 py-6 sm:px-8"
      onSubmit={(e) => {
        e.preventDefault();
        add.mutate({ email: email.trim(), role });
      }}
    >
      <h2 className="text-2xl">Add someone</h2>
      <div>
        <label htmlFor="new-email" className="font-bold">
          Their email
        </label>
        <input
          id="new-email"
          type="email"
          required
          autoComplete="off"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className={FIELD}
        />
      </div>
      <fieldset>
        <legend className="font-bold">What may they do?</legend>
        {ROLE_ORDER.map((option) => (
          <label key={option} className="mt-2 flex min-h-11 items-start gap-3">
            <input
              type="radio"
              name="role"
              value={option}
              checked={role === option}
              onChange={() => setRole(option)}
              className="accent-carbon mt-1 size-5 shrink-0"
            />
            <span>
              <b>{ROLES[option].name}.</b> {ROLES[option].may}
            </span>
          </label>
        ))}
      </fieldset>
      <button
        type="submit"
        disabled={add.isPending}
        className="bg-ribbon min-h-12 justify-self-start rounded-full px-8 font-bold text-white disabled:opacity-60"
      >
        {add.isPending ? "Adding…" : "Add to the firm"}
      </button>
      {add.error && (
        <p role="alert" className="text-ribbon font-bold">
          {add.error.message}
        </p>
      )}
    </form>
  );
}

function PersonRow({ person, isMe }: { person: Person; isMe: boolean }) {
  const cache = useQueryClient();
  const { id, email, role, is_active } = person;
  const [wanted, setWanted] = useState(role);
  const change = async (what: Parameters<typeof changePerson>[1]) => {
    await changePerson(id, what);
    await cache.invalidateQueries({ queryKey: ["admin"] });
  };
  return (
    <>
      <h2 className="font-typed text-lg leading-normal font-bold tracking-normal [overflow-wrap:anywhere] [word-spacing:normal]">
        {email}
      </h2>
      <p className="text-soft text-sm">
        {isMe && "This is you. "}
        {is_active ? `${ROLES[role].name}, added` : "Account turned off. Added"} on{" "}
        {dayOf(person.created_at)}
      </p>
      {!isMe && (
        <div className="mt-4 flex flex-wrap items-end gap-3">
          {is_active && (
            <label className="grid gap-1 text-sm font-bold">
              Role
              <select
                value={wanted}
                onChange={(e) => setWanted(e.target.value as Role)}
                className="border-ink min-h-11 border-2 bg-white px-3 text-base font-normal"
              >
                {ROLE_ORDER.map((option) => (
                  <option key={option} value={option}>
                    {ROLES[option].name}
                  </option>
                ))}
              </select>
            </label>
          )}
          {is_active && wanted !== role && (
            <ConfirmButton
              label="Save the role"
              question={`Make ${email} ${wanted === "admin" ? "an admin" : `a ${wanted}`}? It counts within 15 minutes.`}
              yes="Yes, change it"
              act={() => change({ role: wanted })}
            />
          )}
          {is_active ? (
            wanted === role && (
              <ConfirmButton
                label="Turn off the account"
                question="They're signed out within 15 minutes, and the keys they made stop working for good. You can turn the account on again."
                yes="Yes, turn it off"
                act={() => change({ is_active: false })}
              />
            )
          ) : (
            <ConfirmButton
              label="Turn on the account"
              question={`Let ${email} sign in again, as ${ROLES[role].name.toLowerCase()}, with the same password?`}
              yes="Yes, turn it on"
              act={() => change({ is_active: true })}
            />
          )}
        </div>
      )}
    </>
  );
}
