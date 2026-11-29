# PlatformIO post 스크립트: 부트로더, 파티션 테이블, 앱을 하나의 이미지로 합친다.
# 결과: .pio/build/<env>/firmware.merged.bin (0x0 오프셋에 그대로 플래시/시뮬레이션 가능)
Import("env")  # noqa: F821  (PlatformIO SCons 전역)


def merge_bin(source, target, env):
    build_dir = env.subst("$BUILD_DIR")
    out = f"{build_dir}/firmware.merged.bin"
    images = []
    for offset, image in env.get("FLASH_EXTRA_IMAGES", []):
        images += [env.subst(offset), env.subst(image)]
    images += [env.subst("$ESP32_APP_OFFSET"), f"{build_dir}/firmware.bin"]
    cmd = " ".join(
        [
            '"$PYTHONEXE"',
            '"$OBJCOPY"',
            "--chip esp32 merge_bin",
            f'-o "{out}"',
            "--flash_mode dio --flash_size 4MB",
        ]
        + [f'"{x}"' if not x.startswith("0x") else x for x in images]
    )
    env.Execute(cmd)


env.AddPostAction("$BUILD_DIR/firmware.bin", merge_bin)  # noqa: F821
