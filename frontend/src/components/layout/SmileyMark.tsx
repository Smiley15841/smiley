export function SmileyMark({ className = "h-6 w-6" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 28 28"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      <rect
        x="1.5"
        y="1.5"
        width="25"
        height="25"
        rx="5"
        stroke="currentColor"
        strokeWidth="1.5"
      />
      <circle cx="10" cy="11.5" r="1.4" fill="currentColor" />
      <circle cx="18" cy="11.5" r="1.4" fill="currentColor" />
      <path
        d="M9.5 16.5C10.8 18.4 12.6 19.2 14 19.2C15.4 19.2 17.2 18.4 18.5 16.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
