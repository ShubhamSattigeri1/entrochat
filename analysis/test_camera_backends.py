import cv2

backends = [
    ("DirectShow", cv2.CAP_DSHOW),
    ("MSMF", cv2.CAP_MSMF),
]

for name, backend in backends:
    print(f"\nTesting {name}")

    for index in range(5):
        cap = cv2.VideoCapture(index, backend)

        if cap.isOpened():
            success, frame = cap.read()

            if success:
                print(f"{name}: Camera {index} is working")
                cv2.imshow(f"{name} - Camera {index}", frame)
                cv2.waitKey(2000)
                cv2.destroyAllWindows()

        cap.release()