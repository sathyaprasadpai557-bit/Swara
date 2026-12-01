import React from "react";

interface VeenaEmblemProps {
  size?: number;
}

export const VeenaEmblem: React.FC<VeenaEmblemProps> = ({ size = 56 }) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 100 100"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    aria-label="SwaraSadhana Veena Emblem"
  >
    <defs>
      <linearGradient id="goldGradient" x1="0" y1="0" x2="100" y2="100" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#FFB547" />
        <stop offset="50%" stopColor="#E9B44C" />
        <stop offset="100%" stopColor="#B88324" />
      </linearGradient>
      <radialGradient id="bgGradient" cx="50%" cy="45%" r="55%">
        <stop offset="0%" stopColor="#241A3B" />
        <stop offset="65%" stopColor="#19132D" />
        <stop offset="100%" stopColor="#100B20" />
      </radialGradient>
      <linearGradient id="veenaGradient" x1="50" y1="16" x2="50" y2="86" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#A66CFF" />
        <stop offset="55%" stopColor="#5B349E" />
        <stop offset="100%" stopColor="#2B1854" />
      </linearGradient>
    </defs>
    <circle cx="50" cy="50" r="46" stroke="url(#goldGradient)" strokeWidth="2.2" strokeDasharray="5 3" opacity="0.9" />
    <circle cx="50" cy="50" r="41" fill="url(#bgGradient)" stroke="#A66CFF" strokeWidth="1.3" strokeOpacity="0.55" />
    <path
      d="M50 13 C57 22 68 24 72 34 C78 44 76 58 68 68 C62 77 55 83 50 86 C45 83 38 77 32 68 C24 58 22 44 28 34 C32 24 43 22 50 13 Z"
      fill="none"
      stroke="#E9B44C"
      strokeWidth="0.9"
      strokeOpacity="0.35"
    />
    <path
      d="M47 22 L53 22 L54 50 C62 53 67 60 67 68 C67 78 59 84 50 84 C41 84 33 78 33 68 C33 60 38 53 46 50 Z"
      fill="url(#veenaGradient)"
      stroke="url(#goldGradient)"
      strokeWidth="1.7"
    />
    <path d="M44 22 C42 16 48 13 53 16 C57 18 57 23 53 24" fill="none" stroke="url(#goldGradient)" strokeWidth="2.2" strokeLinecap="round" />
    <circle cx="49" cy="18" r="2.2" fill="#FFB547" />
    <circle cx="50" cy="67" r="10.5" fill="#100B20" stroke="#E9B44C" strokeWidth="1.4" />
    <circle cx="50" cy="67" r="5" fill="none" stroke="#A66CFF" strokeWidth="1.2" />
    <circle cx="50" cy="67" r="2.2" fill="#FFB547" />
    <line x1="46.5" y1="28" x2="53.5" y2="28" stroke="#E9B44C" strokeWidth="1.1" />
    <line x1="46.5" y1="34" x2="53.5" y2="34" stroke="#E9B44C" strokeWidth="1.1" />
    <line x1="46.5" y1="40" x2="53.5" y2="40" stroke="#E9B44C" strokeWidth="1.1" />
    <line x1="46.5" y1="46" x2="53.5" y2="46" stroke="#E9B44C" strokeWidth="1.1" />
    <line x1="48" y1="22" x2="47.5" y2="78" stroke="#F7F1E8" strokeWidth="0.9" opacity="0.9" />
    <line x1="50" y1="22" x2="50" y2="78" stroke="#FFB547" strokeWidth="1.15" />
    <line x1="52" y1="22" x2="52.5" y2="78" stroke="#F7F1E8" strokeWidth="0.9" opacity="0.9" />
    <path d="M22 52 C30 46, 36 58, 43 52 M57 52 C64 46, 70 58, 78 52" stroke="#A66CFF" strokeWidth="1.5" strokeLinecap="round" opacity="0.85" />
  </svg>
);
