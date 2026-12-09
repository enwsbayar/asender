-- Asender: Aseprite side. Connects to the Blender add-on over a local WebSocket.
-- Message format is documented in blender/asender/__init__.py.

local PORT = 34620
local GUIDE = "Blender UV"

local ws
local timer
local connected = false
local linked = {} -- Blender image name -> sprite
local sent = {}   -- Blender image name -> last pixels sent, so unchanged textures are not resent

-- Split the first `count` lines off `data`; returns the lines and the remaining body.
local function header(data, count)
  local fields, pos = {}, 1
  for i = 1, count do
    local e = data:find("\n", pos, true)
    if not e then return nil end
    fields[i] = data:sub(pos, e - 1)
    pos = e + 1
  end
  return fields, data:sub(pos)
end

local function alive(sprite)
  for _, s in ipairs(app.sprites) do
    if s == sprite then return true end
  end
  return false
end

-- Visible layers of frame 1 flattened, without the UV guide.
-- shortcut: frame 1 only, group opacity ignored, tilemap layers skipped; extend for animated textures
local function flatten(sprite)
  local img = Image(sprite.width, sprite.height)
  local function walk(layers)
    for _, layer in ipairs(layers) do
      if layer.isVisible and layer.name ~= GUIDE then
        if layer.isGroup then
          walk(layer.layers)
        elseif layer.isImage and not layer.isTilemap and not layer.isReference then
          local cel = layer:cel(1)
          if cel then
            img:drawImage(cel.image, cel.position, cel.opacity * layer.opacity // 255, layer.blendMode)
          end
        end
      end
    end
  end
  walk(sprite.layers)
  return img
end

-- Polled instead of the sprite "change" event: that event only fires when a stroke ends,
-- polling also catches the canvas while the mouse is still down.
local function sync()
  if not connected then return end
  for name, sprite in pairs(linked) do
    if not alive(sprite) then
      linked[name], sent[name] = nil, nil
    else
      local bytes = flatten(sprite).bytes
      if bytes ~= sent[name] then
        sent[name] = bytes
        ws:sendBinary(table.concat({ "IMAGE", name, sprite.width, sprite.height, "" }, "\n") .. bytes)
      end
    end
  end
end

-- Grow (or shrink) the canvas to Blender's texture size; content stays in the top-left corner and the
-- new area of the bottom layer starts white, the same as Blender fills it.
local function canvas(name, w, h)
  local sprite = linked[name]
  if not (sprite and alive(sprite)) then return end
  local ow, oh = sprite.width, sprite.height
  if ow == w and oh == h then return end
  app.transaction("Blender texture size", function()
    sprite:crop(0, 0, w, h)
    local layer = sprite.layers[1]
    if w <= ow and h <= oh or layer.name == GUIDE or not layer.isImage then return end
    local img = Image(w, h, sprite.colorMode)
    img:clear(Color(255, 255, 255))
    img:drawImage(Image(math.min(ow, w), math.min(oh, h), sprite.colorMode), Point(0, 0), 255, BlendMode.SRC)
    local cel = layer:cel(1)
    if cel then img:drawImage(cel.image, cel.position, 255, BlendMode.SRC) end -- old area kept exactly
    sprite:newCel(layer, 1, img, Point(0, 0))
  end)
end

local function open(name, w, h, pixels)
  local sprite = linked[name]
  if sprite and alive(sprite) then
    canvas(name, w, h) -- the texture may have been resized in Blender meanwhile
    app.sprite = sprite -- already open: keep the user's layers, just show it
    return
  end
  sprite = Sprite(w, h, ColorMode.RGB)
  local img = Image(w, h)
  img.bytes = pixels
  sprite.layers[1].name = "Texture"
  sprite:newCel(sprite.layers[1], 1, img, Point(0, 0))
  local guide = sprite:newLayer()
  guide.name = GUIDE
  app.layer = sprite.layers[1]
  linked[name], sent[name] = sprite, pixels
end

local function line(img, x0, y0, x1, y1, color)
  local dx, dy = math.abs(x1 - x0), -math.abs(y1 - y0)
  local sx, sy = x0 < x1 and 1 or -1, y0 < y1 and 1 or -1
  local err = dx + dy
  while true do
    img:drawPixel(x0, y0, color)
    if x0 == x1 and y0 == y1 then return end
    local e2 = 2 * err
    if e2 >= dy then err = err + dy; x0 = x0 + sx end
    if e2 <= dx then err = err + dx; y0 = y0 + sy end
  end
end

-- UV corners sit on pixel borders; pull right/bottom corners one pixel in so the outline stays inside the face
local function px(v, hi, max)
  local p = v >= hi - 0.01 and math.ceil(v - 0.01) - 1 or math.floor(v + 0.01)
  return math.max(0, math.min(max - 1, p))
end

local function outline(img, face, W, H, color)
  local pts = face.pts
  for i = 1, #pts do
    local a, b = pts[i], pts[i % #pts + 1]
    line(img, px(a[1], face.x1, W), px(a[2], face.y1, H), px(b[1], face.x1, W), px(b[2], face.y1, H), color)
  end
end

-- even-odd rule: is point (x, y) inside the polygon?
local function inside(pts, x, y)
  local c, j = false, #pts
  for i = 1, #pts do
    local a, b = pts[i], pts[j]
    if (a[2] > y) ~= (b[2] > y) and x < (b[1] - a[1]) * (y - a[2]) / (b[2] - a[2]) + a[1] then c = not c end
    j = i
  end
  return c
end

-- Draw every UV face outline on the guide layer; select the faces chosen in Blender, in their own shape.
local function guide(name, w, h, body)
  local sprite = linked[name]
  if not (sprite and alive(sprite)) then return end
  local W, H = sprite.width, sprite.height
  local sx, sy = W / w, H / h -- the sprite may have been resized
  local img = Image(W, H)
  local sel = Selection()
  local faces = {}

  for row in body:gmatch("[^\n]+") do
    local nums = {}
    for n in row:gmatch("%S+") do nums[#nums + 1] = tonumber(n) end
    local pts, x0, y0, x1, y1 = {}, math.huge, math.huge, -math.huge, -math.huge
    for i = 2, #nums - 1, 2 do
      local x, y = nums[i] * sx, nums[i + 1] * sy
      pts[#pts + 1] = { x, y }
      x0, y0, x1, y1 = math.min(x0, x), math.min(y0, y), math.max(x1, x), math.max(y1, y)
    end
    if #pts > 1 then
      faces[#faces + 1] = { pts = pts, x0 = x0, y0 = y0, x1 = x1, y1 = y1, selected = nums[1] == 1 }
    end
  end

  -- pixels of the chosen faces: pixel centres inside the face, plus its edge pixels so thin faces still get some
  local mask, on = Image(W, H), app.pixelColor.rgba(255, 255, 255, 255)
  local l, t, r, b = W, H, -1, -1
  for _, face in ipairs(faces) do
    if face.selected then
      outline(mask, face, W, H, on)
      local fl, ft = math.max(0, math.floor(face.x0)), math.max(0, math.floor(face.y0))
      local fr, fb = math.min(W - 1, math.ceil(face.x1) - 1), math.min(H - 1, math.ceil(face.y1) - 1)
      for y = ft, fb do
        for x = fl, fr do
          if inside(face.pts, x + 0.5, y + 0.5) then mask:drawPixel(x, y, on) end
        end
      end
      l, t, r, b = math.min(l, fl), math.min(t, ft), math.max(r, fr), math.max(b, fb)
    end
  end

  if r < 0 then
    -- no face chosen: faint outlines of every face, just to show the layout
    for _, face in ipairs(faces) do outline(img, face, W, H, app.pixelColor.rgba(0, 0, 0, 45)) end
  else
    -- faces chosen: darken everything else with the layout still drawn on it, and leave the chosen faces
    -- untouched so their pixels stay visible
    img:clear(app.pixelColor.rgba(0, 0, 0, 120))
    for _, face in ipairs(faces) do outline(img, face, W, H, app.pixelColor.rgba(0, 0, 0, 200)) end
    for y = t, b do
      local run
      for x = l, r + 1 do
        local hit = x <= r and mask:getPixel(x, y) ~= 0
        if hit then
          img:drawPixel(x, y, 0)
          run = run or x
        elseif run then
          sel:add(Rectangle(run, y, x - run, 1))
          run = nil
        end
      end
    end
  end

  app.transaction("Blender UV", function()
    local layer
    for _, l in ipairs(sprite.layers) do
      if l.name == GUIDE then layer = l end
    end
    if not layer then
      layer = sprite:newLayer()
      layer.name = GUIDE
    end
    sprite:newCel(layer, 1, img, Point(0, 0))
    sprite.selection = sel
  end)
  app.refresh()
end

local function onreceive(kind, data)
  if kind == WebSocketMessageType.OPEN then
    connected = true
    sent = {} -- Blender may have restarted: send every linked texture again
  end
  if kind == WebSocketMessageType.CLOSE then connected = false end
  if kind ~= WebSocketMessageType.BINARY then return end
  local f, body = header(data, 4)
  if not f then return end
  local w, h = tonumber(f[3]), tonumber(f[4])
  if not w or not h or w < 1 or h < 1 then return end
  if f[1] == "OPEN" and #body == w * h * 4 then
    open(f[2], w, h, body)
  elseif f[1] == "UV" then
    guide(f[2], w, h, body)
  elseif f[1] == "CANVAS" then
    canvas(f[2], w, h)
  end
end

function init(plugin)
  ws = WebSocket {
    url = "ws://127.0.0.1:" .. PORT,
    onreceive = onreceive,
    deflate = false,
    minreconnectwait = 1,
    maxreconnectwait = 5,
  }
  ws:connect()
  timer = Timer { interval = 0.1, ontick = sync }
  timer:start()
end

function exit(plugin)
  if timer then timer:stop() end
  if ws then ws:close() end
end
