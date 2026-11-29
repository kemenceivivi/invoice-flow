import spriteUrl from "../assets/lucide/sprite.svg?url&no-inline";

/** Lucide icon from the SVG sprite (bundled by Vite with a content-hashed file name). */
export function Icon({ name, className = "" }: { name: string; className?: string }) {
  return (
    <svg className={className ? `icon ${className}` : "icon"} aria-hidden="true" focusable="false">
      <use href={`${spriteUrl}#${name}`} />
    </svg>
  );
}
