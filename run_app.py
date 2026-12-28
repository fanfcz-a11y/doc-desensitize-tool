from multiprocessing import freeze_support

from desensitize_tool.app import main

if __name__ == "__main__":
    freeze_support()
    main()
