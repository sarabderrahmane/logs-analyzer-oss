/**
 * cn() — concatène des classNames Tailwind en éliminant les vides.
 *
 * On garde l'utilitaire minimal : pas de twMerge nécessaire ici car les
 * composants ui/* exposent leur surcharge via le seul prop `className`
 * appliqué en dernier (la dernière classe gagne pour un même groupe).
 */
export type ClassValue =
  | string
  | number
  | null
  | false
  | undefined
  | ClassValue[];

export function cn(...inputs: ClassValue[]): string {
  const out: string[] = [];
  const walk = (v: ClassValue): void => {
    if (!v && v !== 0) return;
    if (Array.isArray(v)) {
      v.forEach(walk);
      return;
    }
    out.push(String(v));
  };
  inputs.forEach(walk);
  return out.join(" ");
}
