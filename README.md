<<<<<<< HEAD
# Bambu Printer Manager (Prototype)

여러 대의 PC와 Bambu Lab A1 5대를 사용하는 공용 공간용 서버리스 프린터 상태 확인 프로토타입입니다.

## 주요 기능

- A1 5대 상태 모니터링 (연결, 대기/출력 중/일시정지/오류, 진행률, 작업명, 갱신 시각)
- 설정 화면에서 IP, Access Code, Serial Number(선택) 입력 및 저장 (`settings.json`)
- 프린터별 원샷 MQTT over TLS `연결 테스트` 버튼
- 출력 전 선택 프린터 상태 재확인 및 Bambu Studio 실행 연동
- 모의 모드 지원 (프린터가 없는 환경에서 UI 동작 확인용)
- 실행 로그 저장 (`logs/app.log`)

## 현장 테스트 방법

1. `dist\BambuPrinterManager.exe`를 대상 PC에 복사하여 실행합니다.
2. 우측 상단 `설정` 버튼을 누릅니다.
3. 테스트할 A1 프린터의 `IP 주소`와 `Access Code`를 입력합니다.
   - `Serial Number`를 비워두면 `device/+/report`로 수신을 시도합니다.
   - 연결은 되지만 상태 메시지가 바로 오지 않으면 프린터의 `Serial Number`를 입력 후 다시 테스트합니다. (`pushall` 요청 전송)
4. `연결 테스트` 버튼을 눌러 MQTT over TLS 접속 및 상태 수신 여부를 확인합니다.
5. `저장` 후 메인 화면에서 자동 갱신 및 `Bambu Studio 실행` 동작을 확인합니다.
6. 문제가 발생하면 `로그 폴더` 버튼을 눌러 `logs/app.log` 내용을 확인합니다.
=======
# tree-3dp-mng
>>>>>>> 79cf23b7e68a0a8e9d84b827cf696245b508456b
