#include <stdio.h>

int main()
{
	int N, sum = 0;
	scanf("%d", &N);
	for (; N > 0; N /= 10) sum += N % 10;
	if (sum == 1) printf("10\n");
	else printf("%d\n", sum);
	fflush(stdout);
	return 0;
}