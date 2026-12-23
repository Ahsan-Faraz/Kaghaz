/** The red portable's shell: drawn once, light from the top left. */
export function MachineBody() {
  return (
    <svg viewBox="0 0 1000 600" aria-hidden className="absolute inset-0 size-full">
      <defs>
        <linearGradient id="enamel" x1="0" y1="0" x2="0.25" y2="1">
          <stop offset="0" stopColor="#ea4d3e" />
          <stop offset="0.55" stopColor="#d8372a" />
          <stop offset="1" stopColor="#b52a1f" />
        </linearGradient>
        <linearGradient id="well" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#0d1026" />
          <stop offset="1" stopColor="#232849" />
        </linearGradient>
        <clipPath id="basket">
          <path d="M318 34H682C672 134 594 190 500 190S328 134 318 34Z" />
        </clipPath>
      </defs>
      <ellipse cx="500" cy="584" rx="490" ry="16" fill="#161a3d" opacity=".22" />
      {/* shell */}
      <path
        d="M150 14H850C884 14 902 34 908 66L978 520C984 562 964 586 924 586H76C36 586 16 562 22 520L92 66C98 34 116 14 150 14Z"
        fill="url(#enamel)"
      />
      <path
        d="M150 14H850C884 14 902 34 908 66L911 84C900 52 880 38 846 38H154C120 38 100 52 89 84L92 66C98 34 116 14 150 14Z"
        fill="#ff8171"
        opacity=".75"
      />
      <path
        d="M22 520C16 562 36 586 76 586H924C964 586 984 562 978 520C974 546 956 560 924 560H76C44 560 26 546 22 520Z"
        fill="#8f1e15"
      />
      {/* ribbon spools */}
      {[212, 788].map((x) => (
        <g key={x}>
          <circle cx={x} cy="104" r="62" fill="#8f1e15" />
          <circle cx={x} cy="100" r="58" fill="#161a3d" />
          <circle cx={x} cy="100" r="44" fill="#252c86" />
          <circle cx={x} cy="100" r="30" fill="#161a3d" />
          <circle cx={x} cy="100" r="17" fill="#d9dce8" />
          <path d={`M${x - 17} 100h34M${x} 83v34`} stroke="#7f86a6" strokeWidth="4" />
        </g>
      ))}
      <path d="M212 44 380 24H620L788 44" fill="none" stroke="#252c86" strokeWidth="9" />
      <path d="M212 52 380 32H620L788 52" fill="none" stroke="#c0261b" strokeWidth="7" />
      {/* type basket */}
      <path d="M306 28H694C684 142 602 204 500 204S316 142 306 28Z" fill="#8f1e15" />
      <g clipPath="url(#basket)">
        <path d="M300 20H700V200H300Z" fill="url(#well)" />
        {Array.from({ length: 21 }, (_, i) => {
          const angle = ((i - 10) * 8.2 * Math.PI) / 180;
          const x = (500 + Math.sin(angle) * 172).toFixed(1);
          const y = (14 + Math.cos(angle) * 172).toFixed(1);
          return (
            <path
              key={i}
              d={`M500 40 ${x} ${y}`}
              stroke={i % 2 ? "#aab0c8" : "#7f86a6"}
              strokeWidth="5"
            />
          );
        })}
        <circle cx="500" cy="34" r="44" fill="#0d1026" />
      </g>
      {/* nameplate */}
      <rect x="404" y="216" width="192" height="42" rx="6" fill="#8f1e15" />
      <rect x="404" y="213" width="192" height="42" rx="6" fill="#fcfbf7" />
      {/* keyboard well */}
      <path
        d="M118 272H882C896 272 904 280 906 292L938 524C940 540 930 550 914 550H86C70 550 60 540 62 524L94 292C96 280 104 272 118 272Z"
        fill="#8f1e15"
      />
      <path
        d="M124 282H876C888 282 894 288 896 298L926 522C928 534 921 542 908 542H92C79 542 72 534 74 522L104 298C106 288 112 282 124 282Z"
        fill="url(#well)"
      />
    </svg>
  );
}
