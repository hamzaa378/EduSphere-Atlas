import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';

const component = readFileSync(new URL('./src/views/WebStudioView.vue', import.meta.url), 'utf8');
const start = component.indexOf('<script setup>');
const end = component.indexOf('</script>', start + 14);

test('WebStudioView has a syntactically valid Vue setup script', () => {
  assert.ok(start >= 0 && end > start, 'Expected Vue script setup block');
  const script = component.slice(start + '<script setup>'.length, end);
  const result = spawnSync(process.execPath, ['--check', '--input-type=module'], {
    input: script, encoding: 'utf8', timeout: 15000,
  });
  assert.equal(result.status, 0, result.stderr || result.error?.message || 'Vue script syntax error');
});

test('Studio sidebar styles are CSS, not part of the HTML example string', () => {
  const initialHtmlIndex = component.indexOf("html:'<style>");
  const cssIndex = component.indexOf("css:'body", initialHtmlIndex);
  const scopedStyleIndex = component.indexOf('<style scoped>');
  assert.ok(initialHtmlIndex > 0 && cssIndex > initialHtmlIndex && scopedStyleIndex > cssIndex);
  const sample = component.slice(initialHtmlIndex, cssIndex);
  const styles = component.slice(scopedStyleIndex);
  assert.ok(!sample.includes('Phase 11F'), 'Sidebar styling leaked into the sample HTML');
  assert.ok(!sample.includes('.ide-explorer'), 'IDE styling leaked into the sample HTML');
  assert.match(styles, /\.ide-explorer \.ide-file:focus-visible/);
});

test('Default HTML button matches its JavaScript click handler', () => {
  const initialHtmlIndex = component.indexOf("html:'<style>");
  const cssIndex = component.indexOf("css:'body", initialHtmlIndex);
  const sample = component.slice(initialHtmlIndex, cssIndex);
  assert.match(sample, /<button id="action">/);
  assert.ok(component.includes('document.getElementById("action").addEventListener'));
  assert.ok(!sample.includes('onclick='), 'No inline handlers in isolated preview example');
});
