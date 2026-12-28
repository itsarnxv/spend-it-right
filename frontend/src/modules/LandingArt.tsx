// Abstract symbols only. No example analytics or verification results.
export function ProofEmblem() {
  return (
    <svg viewBox="0 0 152 150" fill="none" stroke="black" strokeWidth="6" aria-hidden="true">
      <path fill="var(--yellow)" d="M76 9 136 32V70Q135 112 76 141 17 112 16 70V32Z" />
      <path d="M47 73v23m29-37v37m29-55v55" strokeWidth="15" />
      <path d="M4 8h20M14 0v18m113 97h24m-12-12v24" strokeWidth="4" />
    </svg>
  );
}
export function ModuleArt({ index }: { index: number }) {
  return (
    <svg
      viewBox="0 0 320 220"
      aria-hidden="true"
      fill="white"
      stroke="black"
      strokeWidth="4"
      className="module-art"
    >
      {index === 0 ? (
        <g transform="rotate(-9 160 110)">
          <rect x="89" y="32" width="155" height="174" fill="black" />
          <rect x="79" y="22" width="155" height="174" />
          <path d="M79 22H234V57H79Z" fill="var(--pink)" />
          <path d="M100 40h64m-62 45h46m-46 20h86m-86 20h63m-63 20h43" strokeWidth="7" />
          <circle cx="214" cy="155" r="42" fill="var(--yellow)" />
          <path d="M214 130 238 141V154Q237 170 214 181 191 170 190 154V141Z" />
        </g>
      ) : index === 1 ? (
        <g>
          <path
            d="M53 58 162 114 102 175 53 58 205 36 162 114 264 91 205 36M162 114 221 181 264 91M102 175H221"
            fill="none"
          />
          {[
            [53, 58],
            [102, 175],
            [205, 36],
            [221, 181],
            [264, 91],
          ].map(([x, y], i) => (
            <circle
              key={x}
              cx={x}
              cy={y}
              r={i % 2 ? 21 : 25}
              fill={["var(--pink)", "white", "var(--yellow)", "var(--mint)", "var(--lav)"][i]}
            />
          ))}
          <circle cx="162" cy="114" r="36" fill="var(--cyan)" />
          <circle cx="162" cy="114" r="12" fill="black" />
        </g>
      ) : (
        <g>
          {["var(--lav)", "var(--pink)", "var(--cyan)"].map((fill, i) => (
            <path
              key={fill}
              fill={fill}
              d={
                "M45 " +
                (64 + i * 31) +
                " C155 " +
                (64 + i * 31) +
                " 154 " +
                (27 + i * 67) +
                " 275 " +
                (27 + i * 67) +
                "v31C154 " +
                (58 + i * 67) +
                " 155 " +
                (95 + i * 31) +
                " 45 " +
                (95 + i * 31) +
                "Z"
              }
            />
          ))}
          <rect x="30" y="61" width="22" height="100" fill="var(--yellow)" />
          {[24, 91, 158].map((y) => (
            <rect key={y} x="267" y={y} width="21" height="37" fill="black" />
          ))}
        </g>
      )}
    </svg>
  );
}
