import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import vm from 'node:vm'

const source = readFileSync(new URL('../desktop/plugin.js', import.meta.url), 'utf8')

function load() {
  const atom = initial => {
    let value = initial
    return { get: () => value, set: next => { value = next } }
  }
  const context = { atom, URL, host: { state: { connectionId: atom('local'), profile: atom('work') } } }
  const script = source.replace(/^import .*$/gm, '').replace('export default {', 'globalThis.plugin = {') +
    '\nglobalThis.maps = { addMindBranches, editMindGraph, legacyMaps, mapBoard, mindLayout, pinFreePositions, restoreBoard, removeMindBranches, boardChatBrief, boardChatReply, matchesLibrary, boardWaitFailure, submittedBoardReply, readMapFile };' +
    '\nglobalThis.library = { deleteLibraryMap, useStorage: value => { storage = value; hydrate(value) }, index: () => $index.get() };'
  vm.runInNewContext(script, context)
  return context
}

test('registers a single mind-map route in its own plugin namespace', () => {
  const { plugin, maps } = load()
  assert.equal(plugin.id, 'branchwork')
  assert.equal(maps.mapBoard().mode, 'mind')
  assert.equal(maps.mapBoard().mindMap.nodes[0].id, 'root')
  assert.match(source, /const ROUTE = '\/branchwork'/)
  assert.doesNotMatch(source, /function (Canvas|Toolbar|TopBar|Compose)\(/)
})

test('card contrast defaults on old maps and survives edits and file import', () => {
  const { maps } = load()
  const old = maps.mapBoard('Root')
  const restored = maps.restoreBoard(old)
  assert.equal(restored.mindMap.nodes[0].contrast, 50)

  const edited = maps.editMindGraph(restored.mindMap, { updateCards: [
    { id: 'root', tone: 'teal', sticker: 'experiment', contrast: 143 }
  ] }, 'root')
  assert.equal(edited.map.nodes[0].contrast, 100)
  assert.equal(edited.map.nodes[0].sticker, 'experiment')
  const imported = maps.readMapFile(JSON.stringify({ format: 'branchwork-map', version: 1, name: 'Root', map: edited.map }))
  assert.equal(imported.map.nodes[0].contrast, 100)
  assert.equal(imported.map.nodes[0].tone, 'teal')
  assert.match(maps.boardChatBrief({ ...restored, mindMap: edited.map }, 'Review', 'root', []), /"contrast":100/)
})

test('a failed library index update leaves the map and its draft intact', () => {
  const { maps, library } = load()
  const owner = 'local|work'
  const scope = { owner, id: 'test-project', name: 'Test' }
  const active = { ...maps.mapBoard('Active'), id: 'active', scope }
  const target = { ...maps.mapBoard('Delete me'), id: 'target', scope }
  const index = { activeId: active.id, boards: [active, target] }
  const data = new Map([
    ['boards-v1', index], ['board:active', active], ['board:target', target], ['chat-draft:target', 'Test draft']
  ])
  let fail = true
  library.useStorage({
    get: (key, fallback) => data.get(key) ?? fallback,
    set: (key, value) => {
      if (fail && key === 'boards-v1') throw new Error('test storage failure')
      data.set(key, value)
    },
    remove: key => data.delete(key)
  })

  assert.equal(library.deleteLibraryMap('target', 'different|work'), false)
  assert.throws(() => library.deleteLibraryMap('target', owner), /test storage failure/)
  assert.equal(data.get('boards-v1'), index)
  assert.equal(library.index().boards.length, 2)
  assert.equal(data.get('board:target'), target)
  assert.equal(data.get('chat-draft:target'), 'Test draft')

  fail = false
  assert.equal(library.deleteLibraryMap('target', owner), true)
  assert.equal(library.index().activeId, 'active')
  assert.equal(data.has('board:target'), false)
  assert.equal(data.has('chat-draft:target'), false)
})

test('legacy library returns only allowed mind maps and keeps the original data intact', () => {
  const { maps } = load()
  const scope = { owner: 'local|work', id: 'my-project', name: 'My project' }
  const map = { nodes: [{ id: 'root', title: 'Imported' }, { id: 'a', parentId: 'root', title: 'First', image: { id: 'image-abc123' } }],
    relations: [{ from: 'root', to: 'a', kind: 'flow', label: 'Next', description: 'Read this' }], work: { root: 'root', done: ['a'] } }
  const entry = { id: 'local', name: 'Board', scope, chat: { id: 'chat', title: 'Project chat' }, mindMap: map }
  const index = { boards: [entry, { ...entry, id: 'foreign', scope: { ...scope, owner: 'local|other' } }, { ...entry, id: 'plan' }] }
  const rows = new Map([
    ['hermes.plugin.whiteboard.boards-v1', index], ['hermes.plugin.whiteboard.board:local', entry], ['hermes.plugin.whiteboard.board:plan', { items: [] }]
  ])
  const found = maps.legacyMaps('local|work', key => rows.get(key))
  assert.equal(found.length, 1)
  assert.equal(found[0].chat.id, 'chat')
  assert.equal(found[0].map.nodes[1].image.id, 'image-abc123')
  assert.equal(found[0].map.relations[0].description, 'Read this')
  assert.equal(found[0].map.work.done[0], 'a')
  assert.notEqual(found[0].map, map)
  assert.equal(entry.mindMap, map)
})

test('image layout reserves square covers and spacing between adjacent cards', () => {
  const { maps } = load()
  const map = maps.restoreBoard({ ...maps.mapBoard('Test'), mindMap: { nodes: [
    { id: 'root', title: 'Root' }, { id: 'a', parentId: 'root', title: 'Photo', image: { id: 'image-abc123' } }, { id: 'b', parentId: 'root', title: 'Next' }
  ] } }, 'local').mindMap
  const layout = maps.mindLayout(map)
  const a = layout.positions.find(node => node.id === 'a')
  const b = layout.positions.find(node => node.id === 'b')
  assert.ok(a.h > 190)
  assert.ok(b.y - b.h / 2 > a.y + a.h / 2)
  assert.match(source, /aspect-ratio:\s*1/)
  assert.match(source, /showModal\(\)/)
})

test('root children and their descendants keep sides through a layout switch and reload', () => {
  const { maps } = load()
  let board = maps.mapBoard('Root')
  const left = maps.addMindBranches({ ...board.mindMap, layout: 'right' }, 'root', ['Left'], 'left')
  const right = maps.addMindBranches(left.map, 'root', ['Right'])
  board = maps.restoreBoard({ ...board, mindMap: maps.addMindBranches(right.map, left.added[0].id, ['Grandchild']).map })
  const points = mode => new Map(maps.mindLayout({ ...board.mindMap, layout: mode }).positions.map(node => [node.title, node]))
  const both = points('both')
  assert.equal(board.mindMap.layout, 'both')
  assert.ok(both.get('Grandchild').x < both.get('Left').x && both.get('Left').x < both.get('Root').x)
  assert.ok(both.get('Right').x > both.get('Root').x)
  assert.ok(points('right').get('Left').x > points('right').get('Root').x)
  assert.equal(board.mindMap.nodes[1].side, 'left')
})

test('free placement pins the existing geometry even when new branches are added', () => {
  const { maps } = load()
  const initial = maps.addMindBranches(maps.mapBoard().mindMap, 'root', ['First']).map
  const pinned = maps.pinFreePositions({ ...initial, layout: 'free' })
  const result = maps.pinFreePositions(maps.addMindBranches(pinned, 'root', ['Second'], 'left').map)
  for (const before of pinned.nodes) {
    const after = result.nodes.find(node => node.id === before.id)
    assert.deepEqual([after.freeX, after.freeY], [before.freeX, before.freeY])
  }
  assert.ok(Number.isFinite(result.nodes.at(-1).freeX))
  assert.equal(result.nodes.at(-1).parentId, 'root')
})

test('sticky notes follow cards, remain on removal and are included in discussion context', () => {
  const { maps } = load()
  const board = maps.mapBoard('Root')
  const created = maps.addMindBranches(board.mindMap, 'root', ['Target', 'Next'])
  const id = created.added[0].id
  const input = maps.restoreBoard({ ...board, mindMap: { ...created.map, stickies: [
    { id: 's1', nodeId: id, tone: 'red', text: 'Evidence here', x: -55, y: 62 },
    { id: 's2', tone: 'blue', text: 'Standalone', x: -250, y: 120 }
  ] } })
  const layout = maps.mindLayout(input.mindMap)
  const target = layout.positions.find(node => node.id === id)
  const next = layout.positions.find(node => node.title === 'Next')
  assert.equal(layout.stickies.find(note => note.id === 's1').x, target.x + 12)
  assert.ok(next.y - next.h / 2 > layout.stickies.find(note => note.id === 's1').y + 94)
  assert.equal(maps.removeMindBranches(input.mindMap, [id]).stickies[0].nodeId, null)
  const prompt = maps.boardChatBrief(input, 'What is missing?', id, [], null, true)
  assert.match(prompt, /Discussion mode is enabled/)
  assert.match(prompt, /"stickies":\[\{"text":"Evidence here"/)
})

test('sticky note sizes round-trip, stay within bounds, and make room for attached notes', () => {
  const { maps } = load()
  const board = maps.mapBoard('Root')
  const added = maps.addMindBranches(board.mindMap, 'root', ['Target', 'Next'])
  const target = added.added[0].id
  const restored = maps.restoreBoard({ ...board, mindMap: { ...added.map, stickies: [
    { id: 'old', x: 10, y: 10, tone: 'red', nodeId: target },
    { id: 'large', x: 10, y: 10, tone: 'purple', text: 'Keep', w: 310.4, h: 192, nodeId: target },
    { id: 'bounded', x: 130, y: 480, w: 800, h: 30 }
  ] } })
  const { stickies, positions, width } = maps.mindLayout(restored.mindMap)
  const [outside, old, large] = stickies
  assert.deepEqual([old.w, old.h], [152, 94])
  assert.deepEqual([large.w, large.h, large.tone, large.text], [310, 192, 'purple', 'Keep'])
  assert.deepEqual([outside.w, outside.h], [420, 94])
  assert.ok(width >= outside.x + outside.w)
  const next = positions.find(node => node.title === 'Next')
  assert.ok(next.y - next.h / 2 > large.y + large.h)
})

test('map search matches case-insensitive terms spread across map, project and chat names', () => {
  const { maps } = load()
  assert.equal(maps.matchesLibrary(' Market  оператор ', 'Marketplace · Демо', 'Проект', 'Оператор'), true)
  assert.equal(maps.matchesLibrary('Market missing', 'Marketplace · Демо', 'Проект', 'Оператор'), false)
})

test('a long board turn can keep working past 150s and respects inactivity and hard limits', () => {
  const { maps } = load()
  assert.equal(maps.boardWaitFailure(0, 0, 151_300), '')
  assert.equal(maps.boardWaitFailure(0, 0, 300_000), 'boardChat.idle')
  assert.equal(maps.boardWaitFailure(0, 299_000, 310_000), '')
  assert.equal(maps.boardWaitFailure(0, 899_000, 900_000), 'boardChat.total')
})

test('stored reply recovery matches the request and ignores truncated map JSON', () => {
  const { maps } = load()
  const ask = { role: 'user', text: 'Build this map' }
  const full = '{"answer":"Use braces {here}","cards":[]}\nExtra {unstructured text}'
  const truncated = '{"answer":"Building","edit":true,"cards":[{"ref":"child","title":"Part A"},'
  assert.equal(maps.submittedBoardReply([ask, { role: 'assistant', text: full }], ask.text), full)
  assert.equal(maps.submittedBoardReply([ask, { role: 'assistant', text: full }], 'A different request'), '')
  assert.equal(maps.submittedBoardReply([ask, { role: 'assistant', text: truncated }], ask.text), '')
  assert.throws(() => maps.boardChatReply(truncated), /before finishing/)
})

test('a local recovery file restores graph and draft without using foreign image or chat pointers', () => {
  const { maps } = load()
  const fixture = { format: 'branchwork-map', version: 1, name: 'Recovered', draft: 'Original request', chat: { id: 'foreign' }, map: {
    nodes: [{ id: 'root', title: 'Recovered' }, { id: 'a', parentId: 'root', title: 'Card', image: { id: 'image-abc123' } }],
    relations: [{ from: 'root', to: 'a', kind: 'flow' }]
  } }
  const parsed = maps.readMapFile(JSON.stringify(fixture))
  assert.equal(parsed.map.nodes.length, 2)
  assert.equal(parsed.map.relations.length, 1)
  assert.equal(parsed.map.nodes[1].image, undefined)
  assert.equal(parsed.draft, fixture.draft)
  assert.equal(parsed.chat, undefined)
})
