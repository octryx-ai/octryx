import type { SimpleIcon } from "simple-icons";

export function renderSimpleIcon(icon: SimpleIcon) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="currentColor"
      aria-hidden="true"
      dangerouslySetInnerHTML={{ __html: `<path d="${icon.path}"></path>` }}
    />
  );
}

export function renderBrandImageIcon(src: string, alt: string) {
  return <img src={src} alt={alt} className="brand-icon-image" />;
}
