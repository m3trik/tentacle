# Workspaces

![The Workspaces panel: the root directory, the name filter, and the tree of workspaces found under it](images/workspaces.png)

Browse a directory tree of workspaces and switch between them, or define a project's file rules, in the
*workspace.mel* format Maya and Blender share.

Opened by name from the UI Browser (Settings ▸ **UI Browser**) in Maya and Blender, and in Blender from **Edit Workspace** on the Workspace menu.

## How it behaves

- **A workspace is a folder holding a `workspace.mel`**, so a project made in one app is a project in the other. The
  tree shows each one's scene count and size.
- **Set to Workspace** points the root at the current workspace's folder; a row's menu opens it or makes it current.
- **New Project** (header) builds a project from your template, and **Save Rules As Template** makes the current
  project's rules that template.
- **In Blender**, which has no project window of its own, the panel also edits a project's root and file rules, each
  change written at once.

## Links

- [Reference Manager](reference_manager.md), for the scene files inside a workspace.
