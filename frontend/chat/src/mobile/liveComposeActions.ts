// The live session's composer actions: attach pictures (made smaller) and send the message with them.

import type { Dispatch, MutableRefObject, SetStateAction } from "react";
import { sendLive } from "./mobileApi";
import { type MobileError } from "./mobileSession";
import type { LiveSession } from "./mobileLiveSessions";
import { MAX_PICTURES, shrinkPicture } from "./pictures";
import { REFUSALS, type Picture } from "./liveSessionText";
import { sendFailure } from "./sendFailure";

type LiveComposer = {
  session: LiveSession;
  draft: string;
  setDraft: Dispatch<SetStateAction<string>>;
  busy: boolean;
  setBusy: (busy: boolean) => void;
  pictures: Picture[];
  setPictures: Dispatch<SetStateAction<Picture[]>>;
  setError: (error: string) => void;
  picker: MutableRefObject<HTMLInputElement | null>;
  // Claimed at once: a second tap before the next render still sees `busy` false.
  inFlight: MutableRefObject<boolean>;
  refresh: () => Promise<void>;
};

async function attachPicture(file: File, { setPictures, setError }: LiveComposer) {
  try {
    const data = await shrinkPicture(file);
    setPictures((current) =>
      current.length >= MAX_PICTURES
        ? current
        : [
            ...current,
            {
              key: `${file.name}-${current.length}-${Date.now()}`,
              preview: `data:image/jpeg;base64,${data}`,
              data,
            },
          ],
    );
  } catch (reason) {
    setError(
      REFUSALS[(reason as Error).message] ??
        "This picture could not be attached.",
    );
  }
}

async function attachPictures(files: FileList | null, composer: LiveComposer) {
  const { busy, setBusy, pictures, setError, picker, inFlight } = composer;
  const chosen = Array.from(files ?? []).slice(
    0,
    MAX_PICTURES - pictures.length,
  );
  if (!chosen.length || busy || inFlight.current) return;
  inFlight.current = true;
  setBusy(true);
  try {
    setError("");
    for (const file of chosen) await attachPicture(file, composer);
  } finally {
    inFlight.current = false;
    setBusy(false);
  }
  if (picker.current) picker.current.value = "";
}

async function sendMessage(composer: LiveComposer) {
  const { session, draft, setDraft, busy, setBusy, pictures, setPictures, setError, inFlight, refresh } = composer;
  const text = draft.trim();
  if ((!text && pictures.length === 0) || busy || inFlight.current) return;
  inFlight.current = true;
  setBusy(true);
  setError("");
  try {
    await sendLive(
      session.deviceId,
      session.peer,
      text,
      pictures.map((picture) => picture.data),
    );
    // Text and pictures added during the send belong to the next message.
    const sent = new Set(pictures.map((picture) => picture.key));
    setDraft((current) => (current.trim() === text ? "" : current));
    setPictures((current) => current.filter((picture) => !sent.has(picture.key)));
    await refresh();
  } catch (reason) {
    const code = (reason as MobileError).code ?? "";
    setError(REFUSALS[code] ?? sendFailure(reason, "The message was not sent."));
  } finally {
    inFlight.current = false;
    setBusy(false);
  }
}

export function liveComposeActions(composer: LiveComposer) {
  return {
    attach: (files: FileList | null) => attachPictures(files, composer),
    submit: () => sendMessage(composer),
  };
}
