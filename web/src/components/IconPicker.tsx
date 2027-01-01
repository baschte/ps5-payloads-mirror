import { useRef } from "react";
import { PayloadIcon } from "./PayloadIcon";

const MAX_FILE_BYTES = 5 * 1024 * 1024;

interface IconPickerProps {
  id: string;
  /** `null`: keep the current icon, `""`: no icon, otherwise an uploaded file (data URI), URL or `@user`. */
  value: string | null;
  onChange: (value: string | null) => void;
  onError: (message: string) => void;
  /** The icon already stored for this mirror, if any. */
  current?: string | null;
  /** Display name, for the placeholder. */
  name: string;
  disabled?: boolean;
}

/** URL the browser can use to preview what the user entered. */
function previewUrl(value: string): string | null {
  const user = /^@([A-Za-z0-9-]+)$/.exec(value.trim());
  if (user) return `https://github.com/${user[1]}.png`;
  return /^(data:image\/|https?:\/\/)/i.test(value.trim()) ? value.trim() : null;
}

/** Sets an icon by file upload or by URL; whichever was used last counts. */
export function IconPicker({
  id,
  value,
  onChange,
  onError,
  current,
  name,
  disabled,
}: IconPickerProps) {
  const fileInput = useRef<HTMLInputElement>(null);
  const uploaded = value?.startsWith("data:") ?? false;
  const preview = value === null ? current : previewUrl(value);

  function handleFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // lets the same file be chosen again
    if (!file) return;
    if (file.size > MAX_FILE_BYTES) {
      onError("The image is larger than 5 MB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => onChange(reader.result as string);
    reader.onerror = () => onError("Could not read the image file.");
    reader.readAsDataURL(file);
  }

  return (
    <div>
      <label className="label" htmlFor={id}>
        Image <span className="font-normal text-faint">(optional)</span>
      </label>
      <div className="flex items-center gap-2.5">
        <PayloadIcon src={preview} name={name} />
        <input
          id={id}
          type="text"
          className="input min-w-0 flex-1"
          placeholder={uploaded ? "Uploaded file" : "Image URL or @github-user"}
          value={uploaded ? "" : (value ?? "")}
          onChange={(e) => onChange(e.target.value || null)}
          disabled={disabled}
        />
        <input
          ref={fileInput}
          type="file"
          accept="image/png,image/jpeg,image/webp,image/gif,image/svg+xml"
          className="hidden"
          aria-label="Image file"
          onChange={handleFile}
          disabled={disabled}
        />
        <button
          type="button"
          className="btn btn-sm btn-ghost"
          onClick={() => fileInput.current?.click()}
          disabled={disabled}
        >
          Upload…
        </button>
      </div>
      <div className="mt-1.5 flex gap-3 text-xs">
        {value !== null && (
          <button
            type="button"
            className="text-brand-600 hover:underline dark:text-brand-300"
            onClick={() => onChange(null)}
            disabled={disabled}
          >
            {value === "" ? "Keep current image" : "Discard selection"}
          </button>
        )}
        {value === null && current && (
          <button
            type="button"
            className="text-brand-600 hover:underline dark:text-brand-300"
            onClick={() => onChange("")}
            disabled={disabled}
          >
            Remove image
          </button>
        )}
      </div>
    </div>
  );
}
