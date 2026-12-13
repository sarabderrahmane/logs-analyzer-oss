/**
 * T-F-04 — Skip-to-content link, premier élément focusable au Tab.
 * Visible uniquement au focus clavier (cf. .skip-to-content dans
 * globals.css). Aide les utilisateurs de lecteurs d'écran et clavier
 * à passer la sidebar.
 */
export function SkipLink({
  targetId = "main-content",
  children = "Aller au contenu principal",
}: {
  targetId?: string;
  children?: React.ReactNode;
}) {
  return (
    <a className="skip-to-content" href={`#${targetId}`}>
      {children}
    </a>
  );
}
