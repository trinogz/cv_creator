/** Skills a description mentions, strongest (longest) match first, then the rest in their given order. */
export function orderSkills(names: string[], text: string): string[] {
  const rank = new Map(names.map((name, index) => [name, index]));
  return [...names].sort((a, b) => {
    const byMention = prominence(b, text) - prominence(a, text);
    if (byMention !== 0) return byMention;
    return (rank.get(a) ?? 0) - (rank.get(b) ?? 0);
  });
}

function prominence(name: string, text: string): number {
  const key = name.toLowerCase().replace(/[^a-z0-9]/g, "");
  if (key.length < 3) return 0;
  const tokens = text.toLowerCase().match(/[a-z0-9]+/g) ?? [];
  const pieces = new Set<string>();
  for (let start = 0; start < tokens.length; start += 1) {
    let piece = "";
    for (const token of tokens.slice(start, start + 3)) {
      piece += token;
      pieces.add(piece);
    }
  }
  const mentioned =
    pieces.has(key) || tokens.some((token) => token.length > key.length && token.includes(key));
  return mentioned ? key.length : 0;
}
