/** Download one generated browser file without navigating away. */
export function downloadFile(filename: string, content: BlobPart, contentType: string): void {
  const url = URL.createObjectURL(new Blob([content], { type: contentType }));
  const anchor = Object.assign(document.createElement("a"), { download: filename, href: url });
  anchor.click();
  URL.revokeObjectURL(url);
}

