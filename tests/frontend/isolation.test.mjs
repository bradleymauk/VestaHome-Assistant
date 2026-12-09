import test from 'node:test';
import assert from 'node:assert/strict';
import net from 'node:net';
import dns from 'node:dns';
import http from 'node:http';
import { writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';

test('network, file writes and child processes fail before external access',()=>{
  for(const operation of [()=>net.connect(7000,'synthetic.invalid'),()=>dns.lookup('synthetic.invalid',()=>{}),()=>http.get('http://synthetic.invalid'),()=>fetch('http://synthetic.invalid'),()=>new WebSocket('ws://synthetic.invalid')]) assert.throws(operation,/Network access is forbidden/);
  assert.throws(()=>writeFileSync('forbidden-frontend-test-output','x'),/Access to this API has been restricted/);
  assert.throws(()=>execFileSync('node',['--version']),/Access to this API has been restricted/);
});
