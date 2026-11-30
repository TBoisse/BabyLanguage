// Same line icons as the website (lucide-style paths, see templates/macros.html).

import Svg, { Circle, Path, Rect } from "react-native-svg";

export type IconName = "planning" | "extract" | "vocabulary" | "learn" | "profile" | "more" | "search";

export function Icon({ name, size = 24, color }: { name: IconName; size?: number; color: string }) {
  const stroke = { stroke: color, strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round", fill: "none" } as const;
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24">
      {name === "planning" && (
        <>
          <Rect x={3} y={4} width={18} height={18} rx={2} {...stroke} />
          <Path d="M16 2v4M8 2v4M3 10h18" {...stroke} />
        </>
      )}
      {name === "extract" && (
        <Path
          d="M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2M7 8h8M7 12h10M7 16h6"
          {...stroke}
        />
      )}
      {name === "vocabulary" && (
        <Path d="M2 4h6a4 4 0 0 1 4 4v13a3 3 0 0 0-3-3H2zM22 4h-6a4 4 0 0 0-4 4v13a3 3 0 0 1 3-3h7z" {...stroke} />
      )}
      {name === "learn" && (
        <>
          <Path d="m12 2 10 5-10 5L2 7z" {...stroke} />
          <Path d="m2 17 10 5 10-5" {...stroke} />
          <Path d="m2 12 10 5 10-5" {...stroke} />
        </>
      )}
      {name === "profile" && (
        <>
          <Circle cx={12} cy={8} r={4} {...stroke} />
          <Path d="M4 21a8 8 0 0 1 16 0" {...stroke} />
        </>
      )}
      {name === "more" && (
        <>
          <Circle cx={5} cy={12} r={1.2} fill={color} />
          <Circle cx={12} cy={12} r={1.2} fill={color} />
          <Circle cx={19} cy={12} r={1.2} fill={color} />
        </>
      )}
      {name === "search" && (
        <>
          <Circle cx={11} cy={11} r={7} {...stroke} />
          <Path d="m21 21-4.3-4.3" {...stroke} />
        </>
      )}
    </Svg>
  );
}
