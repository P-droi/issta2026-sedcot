#include <stdio.h>

int main(void){
	int x = 0;
	for (int i = 0; i < 4; i++) x += (getchar() == '+' ? +1 : -1);
	printf("%d\n", x);
}
