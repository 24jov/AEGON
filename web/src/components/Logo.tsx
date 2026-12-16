export function AegonMark({ size = 24 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="aegon-mark"
    >
      <path d="M12 2.5 20 5.8v5.5c0 4.6-3.1 8-8 10.2-4.9-2.2-8-5.6-8-10.2V5.8L12 2.5Z" />
      <path d="m8.5 11.8 2.4 2.4 4.5-5" />
    </svg>
  );
}
