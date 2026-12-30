import assert from 'node:assert/strict'
import { test } from 'node:test'
import { randomKey } from '../app/utils/random.ts'

test('a random key is 64 hexadecimal characters, and another one each time', () => {
  // Many, so that bytes below 16 are certain to occur: they need a leading zero.
  const keys = Array.from({ length: 100 }, randomKey)
  for (const key of keys) assert.match(key, /^[0-9a-f]{64}$/)
  assert.equal(new Set(keys).size, 100)
})
