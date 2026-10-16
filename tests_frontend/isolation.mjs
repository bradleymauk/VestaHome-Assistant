// Defense in depth for reviewed tests, not a sandbox for arbitrary JavaScript.
import net from 'node:net';
import tls from 'node:tls';
import dns from 'node:dns';
import http from 'node:http';
import https from 'node:https';
import dgram from 'node:dgram';
import { syncBuiltinESMExports } from 'node:module';

function denied() { throw new Error('Network access is forbidden in frontend tests.'); }
net.Socket.prototype.connect = denied;
net.connect = denied;
net.createConnection = denied;
tls.connect = denied;
http.request = denied;
http.get = denied;
https.request = denied;
https.get = denied;
dgram.createSocket = denied;
for (const source of [dns, dns.promises]) {
  for (const key of Object.keys(source)) {
    if (key.startsWith('resolve') || key === 'lookup' || key === 'lookupService' || key === 'reverse') source[key] = denied;
  }
}
globalThis.fetch = denied;
globalThis.WebSocket = class { constructor() { denied(); } };
syncBuiltinESMExports();
