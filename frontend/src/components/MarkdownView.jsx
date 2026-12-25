import React, { useMemo } from "react";
import DOMPurify from "dompurify";
import { marked } from "marked";

marked.setOptions({
  gfm: true,
  breaks: true,
});

/**
 * Renders LLM-generated Markdown safely into structured analytical prose.
 */
export default function MarkdownView({ content }) {
  const html = useMemo(() => {
    if (!content) return "";
    // Strip raw script tags defensively before rendering Markdown
    return DOMPurify.sanitize(marked.parse(String(content)), { USE_PROFILES: { html: true } });
  }, [content]);

  return <div className="md-prose" dangerouslySetInnerHTML={{ __html: html }} />;
}
