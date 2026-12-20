import React, { useMemo } from "react";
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
    const sanitized = String(content).replace(/<script[\s\S]*?>[\s\S]*?<\/script>/gi, "");
    return marked.parse(sanitized);
  }, [content]);

  return <div className="md-prose" dangerouslySetInnerHTML={{ __html: html }} />;
}
