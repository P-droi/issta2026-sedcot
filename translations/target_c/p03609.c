#include <stdio.h>

int main() {
	int x, t;

	scanf("%d%d", &x, &t);
	printf("%d\n", x <= t ? 0 : x - t);
	return 0;
}
