#include <stdio.h>

void solve(int n) {
	int a = (n % 2 == 0) ? 0 : 1;
	int m = (a - n) / 2;
	if (m != 0) solve(m);
	printf("%d", a);
}

int main() {
	int N;
	scanf("%d", &N);
	solve(N);
	return 0;
}