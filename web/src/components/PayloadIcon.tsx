import { useState } from "react";

interface PayloadIconProps {
  /** Image to show: a data URI or URL. */
  src?: string | null;
  /** Display name; its first letter is the placeholder. */
  name: string;
}

/** A mirror's icon, or a neutral placeholder when there is none (or it can't be loaded). */
export function PayloadIcon({ src, name }: PayloadIconProps) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const size = "h-10 w-10 shrink-0 rounded-lg";

  if (src && src !== failedSrc) {
    return (
      <img
        src={src}
        alt=""
        className={`${size} object-contain`}
        onError={() => setFailedSrc(src)}
      />
    );
  }
  return (
    <span
      aria-hidden="true"
      className={`${size} grid place-items-center bg-paper font-display font-semibold text-faint ring-1 ring-line`}
    >
      {name.trim().charAt(0).toUpperCase() || "?"}
    </span>
  );
}
