import cv2

for index in range(10):
    camera = cv2.VideoCapture(index, cv2.CAP_DSHOW)

    if camera.isOpened():
        success, frame = camera.read()

        if success:
            print(f"Camera index {index}: WORKING")
            cv2.imshow(f"Camera {index}", frame)
            cv2.waitKey(1500)
            cv2.destroyAllWindows()
        else:
            print(f"Camera index {index}: Opened, but no frame")

    camera.release()