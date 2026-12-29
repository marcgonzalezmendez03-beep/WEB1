import test from 'node:test';
import assert from 'node:assert/strict';
import {exportSize,shotAt,targetBitrate,codecOrder} from '../src/studio3DSettings.ts';
test('native frame dimensions for 720p through UHD and all formats',()=>{
 assert.deepEqual(exportSize('wide',1080),{width:1920,height:1080});
 assert.deepEqual(exportSize('wide',2160),{width:3840,height:2160});
 assert.deepEqual(exportSize('vertical',1440),{width:1440,height:2560});
 assert.deepEqual(exportSize('square',720),{width:720,height:720});
});
test('all four scenes are shown, including the final frame',()=>{
 assert.equal(shotAt(0,10).shot,0);assert.equal(shotAt(2.5,10).shot,1);
 assert.equal(shotAt(5,10).shot,2);assert.equal(shotAt(7.5,10).shot,3);
 assert.equal(shotAt(10,10).shot,3);assert.ok(shotAt(10,10).progress<=1);
 assert.equal(shotAt(-1,10).shot,0);
});
test('higher quality and 60fps use a higher target bitrate',()=>{
 assert.ok(targetBitrate(2160,30)>targetBitrate(1080,30));assert.ok(targetBitrate(1080,60)>targetBitrate(1080,30));assert.ok(targetBitrate(720,24)>0);
});
test('prefer H.264 MP4, only WebM codecs when the user chooses WebM',()=>{
 assert.deepEqual(codecOrder('auto'),['avc','vp9','vp8']);
 assert.deepEqual(codecOrder('webm'),['vp9','vp8']);
});
