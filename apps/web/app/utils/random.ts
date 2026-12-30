/** 32 random bytes as hex. Not crypto.randomUUID: it is missing when the panel is opened over plain HTTP. */
export function randomKey() {
  return Array.from(crypto.getRandomValues(new Uint8Array(32)), byte => byte.toString(16).padStart(2, '0')).join('')
}
