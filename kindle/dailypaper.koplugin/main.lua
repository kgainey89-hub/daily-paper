--[[
Daily paper for KOReader (Boox, Kindle, any device).

When KOReader starts, when the Kindle wakes, and every 30 minutes, after READY_HOUR, this checks whether
today's paper is out and downloads it to "<home folder>/Daily Paper". It keeps
the last KEEP_DAYS issues. There is also a menu item under Tools > Daily paper.

Set PAPER_URL below to your GitHub Pages address.
]]

local PAPER_URL = "https://kgainey89-hub.github.io/daily-paper/"
local READY_HOUR = 8      -- don't look for the paper before this hour (Kindle's clock)
local KEEP_DAYS = 7

local DataStorage = require("datastorage")
local InfoMessage = require("ui/widget/infomessage")
local NetworkMgr = require("ui/network/manager")
local UIManager = require("ui/uimanager")
local WidgetContainer = require("ui/widget/container/widgetcontainer")
local lfs = require("libs/libkoreader-lfs")
local logger = require("logger")
local _ = require("gettext")

-- Shared by every copy of the plugin (KOReader makes one per screen).
local state = { last_try = nil, timer_on = false }
local CHECK_EVERY = 30 * 60  -- seconds; also checks while the screen never sleeps

local DailyPaper = WidgetContainer:extend{
    name = "dailypaper",
    is_doc_only = false,
}

local function paperDir()
    local home = G_reader_settings:readSetting("home_dir")
    if not home or lfs.attributes(home, "mode") ~= "directory" then
        home = DataStorage:getDataDir() .. "/.."  -- falls back to the KOReader parent folder
    end
    local dir = home .. "/Daily Paper"
    if lfs.attributes(dir, "mode") ~= "directory" then
        lfs.mkdir(dir)
    end
    return dir
end

local function todayPath()
    return paperDir() .. "/paper-" .. os.date("%Y-%m-%d") .. ".pdf"
end

local function httpGet(url, sink)
    local http = require("socket.http")
    local socket = require("socket")
    local socketutil = require("socketutil")
    socketutil:set_timeout(socketutil.FILE_BLOCK_TIMEOUT, socketutil.FILE_TOTAL_TIMEOUT)
    local code = socket.skip(1, http.request{ url = url, sink = sink })
    socketutil:reset_timeout()
    return code
end

local function cleanOld()
    local dir = paperDir()
    local cutoff = os.date("%Y-%m-%d", os.time() - KEEP_DAYS * 86400)
    for f in lfs.dir(dir) do
        local d = f:match("^paper%-(%d%d%d%d%-%d%d%-%d%d)%.pdf$")
        if d and d < cutoff then
            os.remove(dir .. "/" .. f)
        end
    end
end

-- Returns the path of today's paper, or nil and a reason.
function DailyPaper:download()
    local ltn12 = require("ltn12")
    local chunks = {}
    local code = httpGet(PAPER_URL .. "latest.txt", ltn12.sink.table(chunks))
    if code ~= 200 then
        return nil, _("Couldn't reach the paper's website.")
    end
    local latest = table.concat(chunks):match("(%d%d%d%d%-%d%d%-%d%d)")
    if latest ~= os.date("%Y-%m-%d") then
        return nil, _("Today's paper isn't out yet.")
    end
    local path = todayPath()
    local tmp = path .. ".part"
    local fh = io.open(tmp, "wb")
    if not fh then
        return nil, _("Couldn't save the paper.")
    end
    code = httpGet(PAPER_URL .. "paper.pdf", ltn12.sink.file(fh))
    if code ~= 200 then
        os.remove(tmp)
        return nil, _("The download failed.")
    end
    os.rename(tmp, path)
    cleanOld()
    return path
end

function DailyPaper:openPaper(path)
    local ReaderUI = require("apps/reader/readerui")
    ReaderUI:showReader(path)
end

function DailyPaper:fetchNow(interactive)
    local path = todayPath()
    if lfs.attributes(path, "mode") == "file" then
        if interactive then self:openPaper(path) end
        return
    end
    local function go()
        local got, err = self:download()
        if got then
            UIManager:show(InfoMessage:new{ text = _("Today's paper is ready."), timeout = 3 })
            if interactive then self:openPaper(got) end
        else
            logger.info("dailypaper:", err)
            if interactive then UIManager:show(InfoMessage:new{ text = err }) end
        end
    end
    if NetworkMgr:isOnline() then
        go()
    else
        -- Turns Wi-Fi on (or asks first), following KOReader's Network settings.
        NetworkMgr:runWhenOnline(go)
    end
end

function DailyPaper:autoFetch()
    if tonumber(os.date("%H")) < READY_HOUR then return end
    if lfs.attributes(todayPath(), "mode") == "file" then return end
    if state.last_try and os.time() - state.last_try < 600 then return end
    state.last_try = os.time()
    self:fetchNow(false)
end

function DailyPaper:init()
    self.ui.menu:registerToMainMenu(self)
    UIManager:scheduleIn(10, function() self:autoFetch() end)
    if not state.timer_on then
        state.timer_on = true
        local function tick()
            DailyPaper.autoFetch(self)
            UIManager:scheduleIn(CHECK_EVERY, tick)
        end
        UIManager:scheduleIn(CHECK_EVERY, tick)
    end
end

function DailyPaper:onResume()
    UIManager:scheduleIn(5, function() self:autoFetch() end)
end

function DailyPaper:addToMainMenu(menu_items)
    menu_items.dailypaper = {
        text = _("Daily paper"),
        sorting_hint = "tools",
        sub_item_table = {
            {
                text = _("Open today's paper"),
                callback = function() self:fetchNow(true) end,
            },
            {
                text = _("Open the paper folder"),
                callback = function()
                    local FileManager = require("apps/filemanager/filemanager")
                    if FileManager.instance then
                        FileManager.instance:reinit(paperDir())
                    else
                        FileManager:showFiles(paperDir())
                    end
                end,
            },
        },
    }
end

return DailyPaper
