import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Volume2, VolumeX } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, type Rating, type Word } from "../api/client";
import { notify } from "../app/notifications";
import { invalidateLearning, updateMagnet } from "../app/queries";
import { Button } from "./ui/button";
import { ErrorState } from "./feedback";
import { statusLabels } from "./status";

const ratings: Rating[] = [2, 3, 4];

export function StatusPill({ status }: { status?: number | null }) {
  const name = ratings.find((rating) => rating === status);
  const label = name
    ? statusLabels[name]
    : status === 1
      ? statusLabels[1]
      : "No Magnet";
  return (
    <span className={`status-pill status-${name ?? 1}`}>
      <i aria-hidden />
      {label}
    </span>
  );
}

export function BookUnit({ word }: { word: Word }) {
  if (word.book_id === null) return <span>Unassigned vocabulary</span>;
  return (
    <span>
      Book {word.book_id}
      {word.unit_id !== null && ` · Unit ${word.unit_id}`}
    </span>
  );
}

export function WordText({ word }: { word: Word }) {
  return (
    <dl className="word-text">
      {word.word_fa && (
        <div>
          <dt>Persian translation</dt>
          <dd lang="fa" dir="rtl">
            {word.word_fa}
          </dd>
        </div>
      )}
      {word.dsc_en && (
        <div>
          <dt>English definition</dt>
          <dd lang="en" dir="ltr">
            {word.dsc_en}
          </dd>
        </div>
      )}
      {word.exam_en && (
        <div>
          <dt>English example</dt>
          <dd lang="en" dir="ltr">
            {word.exam_en}
          </dd>
        </div>
      )}
      {word.exam_fa && (
        <div>
          <dt>Persian example</dt>
          <dd lang="fa" dir="rtl">
            {word.exam_fa}
          </dd>
        </div>
      )}
    </dl>
  );
}

export function Pronunciation({ word }: { word: Word }) {
  const [state, setState] = useState<
    "idle" | "loading" | "playing" | "speech" | "unavailable"
  >("idle");
  const audio = useRef<HTMLAudioElement>(null);
  const speech = useRef<SpeechSynthesisUtterance>(null);
  const active = useRef(false);

  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      audio.current?.pause();
      if (speech.current) window.speechSynthesis?.cancel();
    };
  }, []);

  function stop() {
    audio.current?.pause();
    if (speech.current) {
      window.speechSynthesis?.cancel();
      speech.current = null;
    }
    setState("idle");
  }

  async function play() {
    if (state === "playing" || state === "speech") {
      stop();
      return;
    }
    if (state === "loading") return;

    setState("loading");
    const player = new Audio(api.audioUrl(word.id));
    audio.current = player;
    player.onended = () => {
      if (active.current) setState("idle");
    };
    try {
      await player.play();
      if (active.current) setState("playing");
    } catch {
      if (!active.current) return;
      if (
        !word.word_en ||
        !window.speechSynthesis ||
        typeof SpeechSynthesisUtterance !== "function"
      ) {
        setState("unavailable");
        return;
      }
      const utterance = new SpeechSynthesisUtterance(word.word_en);
      utterance.lang = "en-US";
      utterance.onend = () => {
        if (active.current) setState("idle");
      };
      utterance.onerror = () => {
        if (active.current && speech.current === utterance)
          setState("unavailable");
      };
      speech.current = utterance;
      setState("speech");
      window.speechSynthesis.speak(utterance);
    }
  }

  const playing = state === "playing" || state === "speech";
  return (
    <div className="pronunciation">
      <Button
        variant="outline"
        size="icon"
        aria-label={playing ? "Stop pronunciation" : "Play pronunciation"}
        onClick={() => void play()}
        disabled={state === "loading"}
      >
        {playing ? (
          <VolumeX size={20} aria-hidden />
        ) : (
          <Volume2 size={20} aria-hidden />
        )}
      </Button>
      <span className="pronunciation-ipa" lang="en" dir="ltr">
        {word.pron}
      </span>
      <span role="status">
        {state === "loading"
          ? "Loading audio…"
          : state === "unavailable"
            ? "Pronunciation is unavailable."
            : state === "speech"
              ? "Playing browser voice"
              : ""}
      </span>
    </div>
  );
}

export function RatingActions({
  word,
  onRated,
}: {
  word: Word;
  onRated?: (status: Rating) => void;
}) {
  const client = useQueryClient();
  const magnet = word.magnet;
  const mutation = useMutation({
    mutationFn: (status: Rating) => {
      if (!magnet) throw new Error("Missing Magnet");
      return api.status(magnet.id, status);
    },
    onSuccess: (updated, status) => {
      updateMagnet(client, word.id, updated);
      onRated?.(status);
      notify(`Status saved as ${statusLabels[status].toLowerCase()}.`);
      void invalidateLearning(client);
    },
  });

  if (!magnet?.selected) return null;
  return (
    <div className="rating-wrap">
      <div className="rating-actions" aria-label="Learning status" role="group">
        {ratings.map((rating) => (
          <Button
            key={rating}
            variant="outline"
            className={`rating-action rating-${rating}`}
            disabled={mutation.isPending}
            aria-pressed={magnet.status_id === rating}
            onClick={() => mutation.mutate(rating)}
          >
            {statusLabels[rating]}
          </Button>
        ))}
      </div>
      {mutation.isError && <ErrorState error={mutation.error} />}
      <p role="status" className="inline-feedback">
        {mutation.isPending ? "Saving status…" : ""}
      </p>
    </div>
  );
}
