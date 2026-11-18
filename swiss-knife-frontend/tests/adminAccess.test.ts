import { test } from 'node:test'
import assert from 'node:assert/strict'
import { adminAccessState } from '../src/domain/adminAccess.ts'

test('unknown session never exposes signin or redirects, even on the login URL', () => {
  for (const isLoginRoute of [true, false]) {
    assert.equal(adminAccessState(false, '', false, isLoginRoute), 'checking')
    assert.equal(adminAccessState(false, '', true, isLoginRoute), 'checking')
  }
})
test('failed session check is recoverable and never becomes signed out', () => {
  assert.equal(adminAccessState(true, 'network failure', false, false), 'unavailable')
  assert.equal(adminAccessState(true, 'network failure', true, true), 'unavailable')
})
test('verified administrators enter the console or wait for their redirect', () => {
  assert.equal(adminAccessState(true, '', true, false), 'authorized')
  assert.equal(adminAccessState(true, '', true, true), 'redirecting')
})
test('only a confirmed non-admin session displays the signin form', () => {
  assert.equal(adminAccessState(true, '', false, false), 'signin')
  assert.equal(adminAccessState(true, '', false, true), 'signin')
})
