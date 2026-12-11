-- vim.ui.input / vim.ui.select (replaces archived dressing.nvim)
return {
  "folke/snacks.nvim",
  priority = 1000,
  lazy = false,
  init = function()
    -- herdr can't read image files (t=f); force inline image data
    if vim.env.HC_TERMINAL_ID then
      vim.env.SNACKS_SSH = "1"
    end
  end,
  opts = {
    input = { enabled = true },
    picker = { enabled = true, ui_select = true },
    image = { enabled = true },
  },
  config = function(_, opts)
    require("snacks").setup(opts)
    -- herdr reports 0 pixel winsize; guess cell size so images get width
    local term = require("snacks.image.terminal")
    local size = term.size
    term.size = function()
      local s = size()
      if s.cell_width == 0 or s.cell_height == 0 then
        s.cell_width, s.cell_height = 7, 16
        s.width, s.height = s.columns * 7, s.rows * 16
        s.scale = 1
      end
      return s
    end
  end,
}
