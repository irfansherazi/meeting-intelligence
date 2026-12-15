"use client";

import { useRef, useState } from "react";
import { cx } from "./ui/cx";

interface Props {
  /** What is happening right now, or null when idle. */
  working: string | null;
  onFiles: (files: File[]) => void;
}

export function UploadDropzone({ working, onFiles }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const pick = (files: FileList | null) => {
    if (files?.length && working === null) onFiles(Array.from(files));
  };

  return (
    <>
      <button
        type="button"
        onClick={() => inputRef.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          pick(event.dataTransfer.files);
        }}
        // aria-disabled instead of disabled, so keyboard focus is not lost while a file uploads.
        aria-disabled={working !== null}
        className={cx(
          "w-full rounded-lg border border-dashed px-3 py-4 text-center text-xs transition",
          dragging ? "border-accent bg-accent-soft" : "border-line hover:border-accent hover:bg-accent-soft/40",
        )}
      >
        <span className="block text-sm font-medium text-ink">{working ?? "Upload a transcript"}</span>
        <span className="mt-0.5 block text-muted">Drop a .txt file or select to browse</span>
        <span className="mt-1 block font-mono text-muted">[00:01:15] Speaker: text</span>
      </button>
      <input
        ref={inputRef}
        type="file"
        accept=".txt,text/plain"
        multiple
        hidden
        aria-label="Transcript files"
        onChange={(event) => {
          pick(event.target.files);
          event.target.value = "";
        }}
      />
    </>
  );
}
