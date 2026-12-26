// Interlocking tiles echo the pieces of information in the ledger.
export function Mark({ hero = false }: { hero?: boolean }) {
  const colors = ["#31e7cf", "#6291ff", "#a78bff", "#5b5bef", "#52bfff"];
  return (
    <svg aria-hidden viewBox="0 0 200 210" className={hero ? "art" : "brand"}>
      <defs>
        <clipPath id={hero ? "hero" : "logo"}>
          <path d="M100 6 184 37V99Q181 160 100 205Q19 160 16 99V37Z" />
        </clipPath>
      </defs>
      <g clipPath={hero ? "url(#hero)" : "url(#logo)"}>
        {Array.from({ length: 30 }, (_, i) => {
          const x = (i % 5) * 40,
            y = Math.floor(i / 5) * 40;
          return (
            <g key={i}>
              <path d={`M${x} ${y}h39v39Z`} fill={colors[(i * 3 + 1) % 5]} />
              <path
                d={`M${x} ${y}v39h39Z`}
                fill={colors[(i + Math.floor(i / 5)) % 5]}
                opacity=".85"
              />
            </g>
          );
        })}
      </g>
      <path
        d="M60 102 89 131 144 73"
        stroke="white"
        strokeWidth="15"
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      />
    </svg>
  );
}
