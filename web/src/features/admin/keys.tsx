"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import type { ApiKey } from "@/lib/api/client";
import { dayOf } from "@/lib/text";

import { AdminPage } from "./admin-page";
import { ConfirmButton } from "./confirm-button";
import { cancelKey, keysQuery, makeKey } from "./queries";
import { ShownOnce } from "./shown-once";
import { keyState } from "./words";

const FIELD = "border-ink mt-2 block min-h-11 w-full max-w-md border-2 bg-white px-3";

/** Keys that let another program look things up in Kaghaz. */
export function Keys() {
  const { data: keys, error } = useQuery(keysQuery);
  return (
    <AdminPage
      title="Keys"
      intro="A key lets another program, such as Claude Desktop, look things up in Kaghaz. It can read, but change nothing."
      error={error}
    >
      {keys && <MakeKey />}
      {!keys && (
        <p role="status" className="mt-8">
          Fetching the keys…
        </p>
      )}
      {keys?.items.length === 0 && <p className="mt-8 font-bold">There are no keys yet.</p>}
      {keys && keys.items.length > 0 && (
        <ul aria-label="Keys" className="mt-8 grid gap-4">
          {keys.items.map((key) => (
            <li key={key.id} className="sheet px-5 py-5 sm:px-8">
              <KeyRow apiKey={key} />
            </li>
          ))}
        </ul>
      )}
      {keys?.next_cursor && <p className="mt-4">Only the newest 100 keys are shown.</p>}
    </AdminPage>
  );
}

function MakeKey() {
  const cache = useQueryClient();
  const [name, setName] = useState("");
  const [days, setDays] = useState(90);
  const [notices, setNotices] = useState(false);
  const make = useMutation({
    mutationFn: makeKey,
    gcTime: 0, // the key must not stay in the cache
    onSuccess: async () => {
      setName("");
      setNotices(false);
      await cache.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  if (make.data)
    return (
      <ShownOnce
        heading={`Your key “${make.data.name}”`}
        secret={make.data.key}
        onDone={make.reset}
      >
        <p>
          Copy it now: it can&apos;t be shown again. Paste it as KAGHAZ_MCP_API_KEY in the settings
          of the other program. The README explains how, under “Use it from Claude Desktop”.
        </p>
      </ShownOnce>
    );
  return (
    <form
      className="sheet mt-8 grid gap-5 px-5 py-6 sm:px-8"
      onSubmit={(e) => {
        e.preventDefault();
        make.mutate({ name: name.trim(), reads_notices: notices, expires_in_days: days });
      }}
    >
      <h2 className="text-2xl">Make a key</h2>
      <div>
        <label htmlFor="key-name" className="font-bold">
          Where will you use it?
        </label>
        <input
          id="key-name"
          required
          maxLength={100}
          placeholder="Claude Desktop, office laptop"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className={FIELD}
        />
      </div>
      <div>
        <label htmlFor="key-days" className="font-bold">
          It stops working after
        </label>
        <select
          id="key-days"
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className={FIELD}
        >
          <option value={30}>30 days</option>
          <option value={90}>90 days</option>
          <option value={365}>1 year</option>
        </select>
      </div>
      <div>
        <label className="flex min-h-11 items-center gap-3 font-bold">
          <input
            type="checkbox"
            aria-describedby="key-notices"
            checked={notices}
            onChange={(e) => setNotices(e.target.checked)}
            className="accent-carbon size-5 shrink-0"
          />
          Let it read our notices too
        </label>
        <p id="key-notices" className="max-w-2xl">
          What the program reads leaves Kaghaz and goes to the company behind it. Names and numbers
          are hidden first, but Kaghaz can miss some.
        </p>
      </div>
      <button
        type="submit"
        disabled={make.isPending || !name.trim()}
        className="bg-ribbon min-h-12 justify-self-start rounded-full px-8 font-bold text-white disabled:opacity-60"
      >
        {make.isPending ? "Making it…" : "Make the key"}
      </button>
      {make.error && (
        <p role="alert" className="text-ribbon font-bold">
          {make.error.message}
        </p>
      )}
    </form>
  );
}

function KeyRow({ apiKey }: { apiKey: ApiKey }) {
  const cache = useQueryClient();
  const state = keyState(apiKey);
  const ended = {
    works: `Works until ${dayOf(apiKey.expires_at)}`,
    expired: `Expired on ${dayOf(apiKey.expires_at)}`,
    cancelled: `Cancelled on ${dayOf(apiKey.revoked_at ?? apiKey.expires_at)}`,
  }[state];
  return (
    <>
      <h2 className="text-xl [overflow-wrap:anywhere]">{apiKey.name}</h2>
      <p className="mt-2 font-bold">{ended}</p>
      <p>{apiKey.reads_notices ? "Reads the law and your notices" : "Reads the law only"}</p>
      <p className="text-soft text-sm">
        {apiKey.last_used_at ? `Last used on ${dayOf(apiKey.last_used_at)}` : "Never used"}
      </p>
      {state === "works" && (
        <div className="mt-4">
          <ConfirmButton
            label="Cancel the key"
            question="The program can't use Kaghaz any more. You can't undo this, but you can make a new key."
            yes="Yes, cancel it"
            act={async () => {
              await cancelKey(apiKey.id);
              await cache.invalidateQueries({ queryKey: ["admin"] });
            }}
          />
        </div>
      )}
    </>
  );
}
