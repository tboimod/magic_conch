# Magic Conch Mod Documentation

## 📚 목차 (Table of Contents)

- [한국어 설명(Korean)](docs/Korean.md)
- [English Guide](docs/English.md)
- [RNG 비교 테스트: mc test / mc predict](docs/RNG-testing.md)
- 방 첫 사용·인접 방·층별 검증: `mc test rooms`, 실제 사용 관측: `mc watch` / `mc stats`
- 답변은 런·방·사용 횟수로 고정되는 시드 기반 PRNG를 사용합니다. 방 입장 후 대기 시간이나 다른 방에서의 사용은 결과를 바꾸지 않습니다.
- 사용 제한은 방당(Attempts per Room)과 층당(Attempts per Floor)을 MCM General에서 따로 정합니다. 둘 다 정하면 먼저 다 쓴 쪽에서 막힙니다. 층당 제한을 켜면 횟수 표시에 `F사용/제한`이 붙습니다.
- 사용 횟수 표시는 화면 오른쪽 아래 모서리에서 HUD 포인트로 고정된 거리(기본 오른쪽 56·아래 36, HUD Offset만큼 추가 이동)에 그립니다. 알약/카드 칸과 같은 기준이라 해상도와 관계없이 그 칸 바로 위에 있고, 긴 카드·룬 이름과도 1포인트 이상 떨어집니다. MCM Display에서 조정하고 `conch hud`로 화면 크기·HUD Offset별 위치와 알약/카드 칸과의 간격을 검사합니다.
- 실제 화면 겹침 검사: 런 진행 중 `python tools/hud_check.py [--reload]`가 게임 창을 해상도 8종으로 바꾸고, 알약·카드·긴 이름 카드·룬·영혼석·포켓 2칸·포켓 액티브를 차례로 쥐여 준 뒤 카운터를 켠/끈 화면을 캡처합니다. 픽셀 차이로 카운터와 포켓 아이템 영역을 구해 1포인트 이내로 붙거나 겹치면 FAIL입니다. 끝나면(오류가 나도) 창 크기와 원래 포켓 아이템을 되돌리고, 캡처와 표시 시트는 임시 폴더 `magic_conch_hud_check`에 남깁니다. Conch's Blessing `conch_test` 벤치가 도는 중이면 시작하지 않습니다(`--force`). HUD Offset은 Lua로 바꿀 수 없어 현재 게임 설정값으로 검사합니다. Pillow·numpy가 필요합니다.
- 콘솔 명령 `conch`는 `mc`와 같습니다(`conch test`, `conch predict`, `conch hud` 등). Mod Config Menu는 `mc` 명령을 받으면 설정 메뉴를 열고 닫으므로, MCM이 켜져 있으면 `conch`를 쓰세요.
- 콘솔 입력 없이 명령 실행: `tools/queue.sh 'conch hud'`는 저장 파일(`data/!magic_conch/save1.dat`)에 `__MCQ__CMD|명령` 줄을 추가하고, 런 중 10업데이트마다 실행·삭제합니다. Lua 수정 후에는 `tools/queue.sh 'luamod !magic_conch_3540206030'`를 먼저 단독으로 넣습니다.
- 다른 모드 API: 사용 횟수 조회, 결과 위치 설정, 호출별 유형·ID·문구 지정 실행과 별도의 다음 답변 예약·조회·취소 API를 지원합니다. [한국어 API 가이드](docs/Korean.md#사용-횟수와-결과-텍스트-위치)를 참고하세요.

---

## 참고사항 (Note)
새로운 언어를 추가하고 싶다면 PR 남겨주세요.
- If you want to add a new language, please leave a PR.

자세한 사용법, 언어 추가/수정 방법 등은 위 문서를 참고하세요.
- For detailed usage and language/translation instructions, see the documents above.
